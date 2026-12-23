// Multi-slot shared-weight shard worker for HelixLLM Phase 2 (Micro-Batch Pipeline).
// One loaded shard serves up to MAX_SLOTS independent user KV caches simultaneously —
// mirroring how datacenter GPUs share model weights across concurrent requests.
// Reads ONLY its standalone shard file; never opens or maps the full model.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <fcntl.h>
#include <fstream>
#include <stdexcept>
#include <string>
#include <sys/mman.h>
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
constexpr int context = 32, layerCount = 36, MAX_SLOTS = 16;

void require(bool ok, const char* msg = "Invalid shard, frame or numerical result.") {
    if (!ok) throw std::runtime_error(msg);
}

uint32_t readU32() {
    uint32_t value;
    require(fread(&value, sizeof(value), 1, stdin) == 1, "Short header read.");
    return value;
}

uint64_t readU64() {
    uint64_t value;
    require(fread(&value, sizeof(value), 1, stdin) == 1, "Short u64 read.");
    return value;
}

struct Tensor {
    const unsigned char* data = nullptr;
    int bits = 0, columns = 0, rows = 0, stride = 0;

    Tensor() = default;
    Tensor(const unsigned char* shard, size_t shardBytes, int columns, int rows = 1)
        : columns(columns), rows(rows) {
        const size_t offset = static_cast<size_t>(readU64());
        bits = static_cast<int>(readU32());
        require(bits == (rows == 1 ? 32 : 4) || (rows > 1 && bits == 6), "Unsupported tensor bits.");
        stride = rows == 1 ? columns * 4 : columns / 256 * (bits == 4 ? 144 : 210);
        require(offset % 4 == 0 && offset + size_t(rows) * stride <= shardBytes, "Tensor out of shard bounds.");
        data = shard + offset;
    }

    Values project(const Values& input) const {
        require(rows > 1 && input.size() == size_t(columns) && columns <= 9728, "Invalid projection shape.");
        alignas(64) unsigned char packed[40 * 320];
        quantize_row_q8_K(input.data(), packed, columns);
        auto dot = bits == 4 ? ggml_vec_dot_q4_K_q8_K : ggml_vec_dot_q6_K_q8_K;
        Values output(rows);
        for (int i = 0; i < rows; ++i)
            dot(columns, &output[i], 0, data + size_t(i) * stride, 0, packed, 0, 1);
        return output;
    }

    Values normalize(Values values) const {
        require(rows == 1 && values.size() % columns == 0, "Invalid normalize shape.");
        const float* scales = reinterpret_cast<const float*>(data);
        for (size_t start = 0; start < values.size(); start += columns) {
            double sum = 0;
            for (int i = 0; i < columns; ++i) sum += values[start + i] * values[start + i];
            const float factor = 1.f / sqrtf(float(sum / columns) + 1e-6f);
            for (int i = 0; i < columns; ++i) values[start + i] *= factor * scales[i];
        }
        return values;
    }
};

void rotate(Values& vector, int position) {
    for (int i = 0; i < 64; ++i) {
        const double angle = position * std::pow(5000000.0, -i / 64.0);
        const float cosine = std::cos(angle), sine = std::sin(angle);
        for (size_t k = i; k < vector.size(); k += groupWidth) {
            const float left = vector[k], right = vector[k + 64];
            vector[k] = left * cosine - right * sine;
            vector[k + 64] = left * sine + right * cosine;
        }
    }
}

struct Layer {
    Tensor norm, query, key, value, queryNorm, keyNorm, output, postNorm, gate, up, down;
    std::vector<Values> keys[MAX_SLOTS];
    std::vector<Values> values[MAX_SLOTS];

    Layer(const unsigned char* shard, size_t shardBytes)
        : norm(shard, shardBytes, width),
          query(shard, shardBytes, width, 4096),
          key(shard, shardBytes, width, 1024),
          value(shard, shardBytes, width, 1024),
          queryNorm(shard, shardBytes, 128),
          keyNorm(shard, shardBytes, 128),
          output(shard, shardBytes, 4096, width),
          postNorm(shard, shardBytes, width),
          gate(shard, shardBytes, width, 9728),
          up(shard, shardBytes, width, 9728),
          down(shard, shardBytes, 9728, width) {}

    void forward(Values& state, int slot, int position) {
        auto& kcache = keys[slot];
        auto& vcache = values[slot];
        if (!position) { kcache.clear(); vcache.clear(); }
        require(position == int(kcache.size()) && position < context, "Bad KV position.");
        auto input = norm.normalize(state);
        auto queries = queryNorm.normalize(query.project(input));
        kcache.push_back(keyNorm.normalize(key.project(input)));
        vcache.push_back(value.project(input));
        rotate(queries, position);
        rotate(kcache.back(), position);
        Values attention(4096);
        for (int head = 0; head < heads; ++head) {
            const int queryBase = head * groupWidth, keyBase = head / 4 * groupWidth;
            Values scores(position + 1);
            for (int token = 0; token <= position; ++token) {
                for (int i = 0; i < groupWidth; ++i)
                    scores[token] += queries[queryBase + i] * kcache[token][keyBase + i];
                scores[token] /= sqrtf(float(groupWidth));
            }
            const float maximum = *std::max_element(scores.begin(), scores.end());
            float mass = 0;
            for (float& s : scores) { s = std::exp(s - maximum); mass += s; }
            for (int token = 0; token <= position; ++token)
                for (int i = 0; i < groupWidth; ++i)
                    attention[queryBase + i] += (scores[token] / mass) * vcache[token][keyBase + i];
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
    require(argc == 2, "Usage: pipe_worker <shard-file>");
    int fd = open(argv[1], O_RDONLY | O_NOFOLLOW);
    struct stat info{};
    require(fd >= 0 && !fstat(fd, &info) && info.st_size > 0, "Cannot stat shard file.");
    const size_t shardBytes = static_cast<size_t>(info.st_size);
    auto shard = static_cast<const unsigned char*>(
        mmap(nullptr, shardBytes, PROT_READ, MAP_PRIVATE, fd, 0));
    require(shard != MAP_FAILED, "mmap failed.");
    close(fd);
    ggml_cpu_init();

    const int begin = static_cast<int>(readU32());
    const int end = static_cast<int>(readU32());
    require(0 <= begin && begin < end && end <= layerCount, "Invalid layer range.");

    std::vector<Layer> layers;
    layers.reserve(end - begin);
    for (int i = begin; i < end; ++i) layers.emplace_back(shard, shardBytes);

    Tensor finalNorm, embedding;
    if (begin == 0 || end == layerCount) {
        if (end == layerCount) finalNorm = Tensor(shard, shardBytes, width);
        embedding = Tensor(shard, shardBytes, width, vocabulary);
        require(embedding.bits == 6, "Expected Q6_K embedding table.");
    }

    require(fwrite("OK", 1, 2, stdout) == 2 && !fflush(stdout), "Failed to send OK.");

    while (true) {
        uint32_t slot;
        if (fread(&slot, sizeof(slot), 1, stdin) != 1) break;
        require(slot < MAX_SLOTS, "Slot out of range.");
        const uint32_t position = readU32();
        require(position < context, "Position out of context.");
        const uint32_t emit = readU32();
        require(emit <= 1, "Invalid emit flag.");
        Values state(width);
        if (begin == 0) {
            const uint32_t token = readU32();
            require(token < vocabulary, "Invalid token ID.");
            dequantize_row_q6_K(embedding.data + size_t(token) * embedding.stride, state.data(), width);
        } else {
            require(fread(state.data(), sizeof(float), width, stdin) == width, "Short hidden read.");
        }

        for (auto& layer : layers) layer.forward(state, static_cast<int>(slot), static_cast<int>(position));
        if (end == layerCount && emit) state = embedding.project(finalNorm.normalize(state));
        for (float score : state) require(std::isfinite(score), "Non-finite output.");

        std::ifstream status("/proc/self/status");
        std::string line;
        uint32_t peak = 0;
        while (std::getline(status, line)) {
            if (line.rfind("VmHWM:", 0) == 0) {
                peak = static_cast<uint32_t>(std::stoul(line.substr(6)));
                break;
            }
        }
        require(peak > 0, "Could not read VmHWM.");
        require(fwrite(&peak, sizeof(peak), 1, stdout) == 1, "Short peak write.");
        require(fwrite(state.data(), sizeof(float), state.size(), stdout) == state.size(), "Short state write.");
        require(!fflush(stdout), "Flush failed.");
    }
    munmap(const_cast<unsigned char*>(shard), shardBytes);
    return 0;
} catch (const std::exception& error) {
    std::fprintf(stderr, "%s\n", error.what());
    return 1;
}
