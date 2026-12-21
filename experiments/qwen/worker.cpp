// One worker owns a contiguous range of the pinned Qwen3-4B decoder.
// Linux x86-64, little endian. Local pipes carry bounded binary frames.
// This is a numerical experiment for one specific model and library build.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <stdexcept>
#include <sys/mman.h>
#include <fstream>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

extern "C" {
void ggml_cpu_init();
void quantize_row_q8_K(const float*, void*, int64_t);
void dequantize_row_q6_K(const void*, float*, int64_t);
void ggml_vec_dot_q4_K_q8_K(int, float*, size_t, const void*, size_t, const void*, size_t, int);
void ggml_vec_dot_q6_K_q8_K(int, float*, size_t, const void*, size_t, const void*, size_t, int);
}

using Values = std::vector<float>;
constexpr int width = 2560, vocabulary = 151936, heads = 32, groupWidth = 128;
constexpr int context = 32, layerCount = 36;
constexpr size_t fileBytes = 2497280480;

void require(bool ok) {
    if (!ok) throw std::runtime_error("Invalid model, frame or numerical result.");
}

uint32_t readNumber() {
    uint32_t value;
    require(fread(&value, sizeof(value), 1, stdin) == 1);
    return value;
}

// Python supplies verified offsets from the model directory. The worker
// independently bounds each view before any native numerical kernel runs.
struct Tensor {
    const unsigned char* data;
    int bits, columns, rows, stride;

    Tensor(const unsigned char* model, int columns, int rows = 1)
        : columns(columns), rows(rows) {
        const size_t offset = readNumber();
        bits = readNumber();
        require(bits == (rows == 1 ? 32 : 4) || (rows > 1 && bits == 6));
        stride = rows == 1 ? columns * 4 : columns / 256 * (bits == 4 ? 144 : 210);
        require(offset % 4 == 0 && offset + size_t(rows) * stride <= fileBytes);
        data = model + offset;
    }

    Values project(const Values& input) const {
        require(rows > 1 && input.size() == size_t(columns) && columns <= 9728);
        alignas(64) unsigned char packed[40 * 320];
        quantize_row_q8_K(input.data(), packed, columns);
        auto dot = bits == 4 ? ggml_vec_dot_q4_K_q8_K : ggml_vec_dot_q6_K_q8_K;
        Values output(rows);
        for (int i = 0; i < rows; ++i)
            dot(columns, &output[i], 0, data + size_t(i) * stride, 0, packed, 0, 1);
        return output;
    }

    Values normalize(Values values) const {
        require(rows == 1 && values.size() % columns == 0);
        const float* scales = reinterpret_cast<const float*>(data);
        for (size_t start = 0; start < values.size(); start += columns) {
            double sum = 0;
            for (int i = 0; i < columns; ++i)
                sum += values[start+i] * values[start+i];
            const float factor = 1.f / sqrtf(float(sum / columns) + 1e-6f);
            for (int i = 0; i < columns; ++i)
                values[start+i] *= factor * scales[i];
        }
        return values;
    }
};

// Qwen3 rotates the first and second halves of each attention head together.
void rotate(Values& vector, int position) {
    for (int i = 0; i < 64; ++i) {
        const double angle = position * std::pow(5000000.0, -i / 64.0);
        const float cosine = std::cos(angle), sine = std::sin(angle);
        for (size_t k = i; k < vector.size(); k += groupWidth) {
            const float left = vector[k], right = vector[k+64];
            vector[k] = left * cosine - right * sine;
            vector[k+64] = left * sine + right * cosine;
        }
    }
}

struct Layer {
    Tensor norm, query, key, value, queryNorm, keyNorm, output, postNorm, gate, up, down;
    std::vector<Values> keys, values;

    explicit Layer(const unsigned char* model) :
        norm(model, width), query(model, width, 4096), key(model, width, 1024),
        value(model, width, 1024), queryNorm(model, 128), keyNorm(model, 128),
        output(model, 4096, width), postNorm(model, width), gate(model, width, 9728),
        up(model, width, 9728), down(model, 9728, width) {}

    void forward(Values& state, int position) {
        if (!position) { keys.clear(); values.clear(); }
        require(position == int(keys.size()) && position < context);
        auto input = norm.normalize(state);
        auto queries = queryNorm.normalize(query.project(input));
        keys.push_back(keyNorm.normalize(key.project(input)));
        values.push_back(value.project(input));
        rotate(queries, position);
        rotate(keys.back(), position);
        Values attention(4096);
        // Four query heads share one key and value head. Only earlier and
        // current tokens are in the cache, so the attention is causal.
        for (int head = 0; head < heads; ++head) {
            const int queryBase = head * groupWidth, keyBase = head / 4 * groupWidth;
            Values scores(position+1);
            for (int token = 0; token <= position; ++token) {
                for (int i = 0; i < groupWidth; ++i)
                    scores[token] += queries[queryBase+i] * keys[token][keyBase+i];
                scores[token] /= sqrtf(float(groupWidth));
            }
            const float maximum = *std::max_element(scores.begin(), scores.end());
            float mass = 0;
            for (float& score : scores) { score = std::exp(score - maximum); mass += score; }
            for (int token = 0; token <= position; ++token)
                for (int i = 0; i < groupWidth; ++i)
                    attention[queryBase+i] += (scores[token] / mass) * values[token][keyBase+i];
        }
        auto projected = output.project(attention);
        for (int i = 0; i < width; ++i) state[i] += projected[i];
        auto normalized = postNorm.normalize(state);
        auto gates = gate.project(normalized);
        auto expanded = up.project(normalized);
        for (size_t i = 0; i < gates.size(); ++i)
            gates[i] *= expanded[i] / (1.f + std::exp(-gates[i]));
        auto update = down.project(gates);
        for (int i = 0; i < width; ++i) state[i] += update[i];
    }
};

int main(int argc, char** argv) try {
    require(argc == 2);
    int descriptor = open(argv[1], O_RDONLY | O_NOFOLLOW);
    struct stat info{};
    require(descriptor >= 0 && !fstat(descriptor, &info) && info.st_size == fileBytes);
    auto model = static_cast<const unsigned char*>(
        mmap(nullptr, fileBytes, PROT_READ, MAP_PRIVATE, descriptor, 0));
    require(model != MAP_FAILED);
    close(descriptor);
    ggml_cpu_init();
    int begin = int(readNumber()), end = int(readNumber());
    require(0 <= begin && begin < end && end <= layerCount);
    std::vector<Layer> layers;
    for (int i = begin; i < end; ++i) layers.emplace_back(model);
    Tensor finalNorm(model, width), embedding(model, width, vocabulary);
    require(embedding.bits == 6);
    require(fwrite("OK", 1, 2, stdout) == 2 && !fflush(stdout));
    while (true) {
        uint32_t position;
        if (fread(&position, sizeof(position), 1, stdin) != 1) break;
        require(position < context);
        uint32_t emit = readNumber();
        require(emit <= 1);
        Values state(width);
        if (begin == 0) {
            uint32_t token = readNumber();
            require(token < vocabulary);
            dequantize_row_q6_K(embedding.data + size_t(token)*embedding.stride, state.data(), width);
        } else
            require(fread(state.data(), sizeof(float), width, stdin) == width);

        for (auto& layer : layers) layer.forward(state, int(position));
        if (end == layerCount && emit) state = embedding.project(finalNorm.normalize(state));
        for (float score : state) require(std::isfinite(score));
        // The resource-usage record can include the parent's pre-exec peak.
        // Read this worker's own resident high-water mark instead.
        std::ifstream status("/proc/self/status");
        std::string line;
        uint32_t peak = 0;
        while (std::getline(status, line)) {
            if (line.rfind("VmHWM:", 0) == 0) {
                peak = uint32_t(std::stoul(line.substr(6)));
                break;
            }
        }
        require(peak > 0);
        require(fwrite(&peak, sizeof(peak), 1, stdout) == 1);
        require(fwrite(state.data(), sizeof(float), state.size(), stdout) == state.size());
        require(!fflush(stdout));
    }
    munmap(const_cast<unsigned char*>(model), fileBytes);
    return 0;
} catch (const std::exception& error) {
    std::fprintf(stderr, "%s\n", error.what());
    return 1;
}
