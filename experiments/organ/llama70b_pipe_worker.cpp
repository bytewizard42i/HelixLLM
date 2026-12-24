// Multi-slot shared-weight Llama 3.3 70B shard worker (OpenMP + up to MAX_SLOTS KV caches).
// ONE loaded 39.60 GiB sharded model serves multiple independent users simultaneously —
// mirroring datacenter weight sharing across Penelope + Chuck + Terry.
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
void dequantize_row_q4_K(const void*, float*, int64_t);
void dequantize_row_q6_K(const void*, float*, int64_t);
void ggml_vec_dot_q4_K_q8_K(int, float*, size_t, const void*, size_t, const void*, size_t, int);
void ggml_vec_dot_q5_K_q8_K(int, float*, size_t, const void*, size_t, const void*, size_t, int);
void ggml_vec_dot_q6_K_q8_K(int, float*, size_t, const void*, size_t, const void*, size_t, int);
}

using Values = std::vector<float>;
constexpr int width = 8192, ffnWidth = 28672, vocabulary = 128256;
constexpr int heads = 64, kvHeads = 8, groupWidth = 128;
constexpr int kvDim = kvHeads * groupWidth;
constexpr int context = 128, layerCount = 80, MAX_SLOTS = 8;
constexpr float rmsEps = 1e-5f;

void require(bool ok, const char* msg = "Invalid 70B pipe shard, frame or result.") {
    if (!ok) throw std::runtime_error(msg);
}

uint32_t readU32() {
    uint32_t v;
    require(fread(&v, sizeof(v), 1, stdin) == 1, "Short u32 read.");
    return v;
}

uint64_t readU64() {
    uint64_t v;
    require(fread(&v, sizeof(v), 1, stdin) == 1, "Short u64 read.");
    return v;
}

struct Tensor {
    const unsigned char* data = nullptr;
    int bits = 0, columns = 0, rows = 0, stride = 0;

    Tensor() = default;
    Tensor(const unsigned char* shard, size_t shardBytes, int columns, int rows = 1)
        : columns(columns), rows(rows) {
        const size_t offset = static_cast<size_t>(readU64());
        bits = static_cast<int>(readU32());
        require(bits == (rows == 1 ? 32 : 4) || (rows > 1 && (bits == 5 || bits == 6)), "Unsupported tensor bits.");
        const int blockBytes = bits == 4 ? 144 : (bits == 5 ? 176 : 210);
        stride = rows == 1 ? columns * 4 : (columns / 256) * blockBytes;
        require(offset % 4 == 0 && offset + size_t(rows) * stride <= shardBytes, "Tensor out of shard bounds.");
        data = shard + offset;
    }

    Values project(const Values& input) const {
        require(rows > 1 && input.size() == size_t(columns) && columns <= ffnWidth, "Invalid projection shape.");
        alignas(64) unsigned char packed[112 * 320];
        quantize_row_q8_K(input.data(), packed, columns);
        auto dot = bits == 4 ? ggml_vec_dot_q4_K_q8_K : (bits == 5 ? ggml_vec_dot_q5_K_q8_K : ggml_vec_dot_q6_K_q8_K);
        Values output(rows);
        #pragma omp parallel for schedule(static) if(rows >= 256)
        for (int i = 0; i < rows; ++i)
            dot(columns, &output[i], 0, data + size_t(i) * stride, 0, packed, 0, 1);
        return output;
    }

    Values normalize(Values values) const {
        require(rows == 1 && values.size() == size_t(columns), "Invalid normalize shape.");
        const float* scales = reinterpret_cast<const float*>(data);
        double sum = 0.0;
        for (int i = 0; i < columns; ++i) sum += double(values[i]) * double(values[i]);
        const float factor = 1.0f / std::sqrt(float(sum / columns) + rmsEps);
        for (int i = 0; i < columns; ++i) values[i] *= factor * scales[i];
        return values;
    }
};

void rotateLlama(Values& vec, int position, const float* ropeFreqs) {
    for (int i = 0; i < groupWidth / 2; ++i) {
        const double invFreq = 1.0 / (std::pow(500000.0, (2.0 * i) / groupWidth) * double(ropeFreqs[i]));
        const double angle = double(position) * invFreq;
        const float c = static_cast<float>(std::cos(angle));
        const float s = static_cast<float>(std::sin(angle));
        for (size_t base = 0; base < vec.size(); base += groupWidth) {
            const float x0 = vec[base + 2 * i];
            const float x1 = vec[base + 2 * i + 1];
            vec[base + 2 * i] = x0 * c - x1 * s;
            vec[base + 2 * i + 1] = x0 * s + x1 * c;
        }
    }
}

struct Layer {
    Tensor norm, query, key, value, output, postNorm, gate, up, down;
    std::vector<Values> keys[MAX_SLOTS];
    std::vector<Values> values[MAX_SLOTS];

    Layer(const unsigned char* shard, size_t shardBytes)
        : norm(shard, shardBytes, width),
          query(shard, shardBytes, width, width),
          key(shard, shardBytes, width, kvDim),
          value(shard, shardBytes, width, kvDim),
          output(shard, shardBytes, width, width),
          postNorm(shard, shardBytes, width),
          gate(shard, shardBytes, width, ffnWidth),
          up(shard, shardBytes, width, ffnWidth),
          down(shard, shardBytes, ffnWidth, width) {}

    void forward(Values& state, int slot, int position, const float* ropeFreqs) {
        auto& kcache = keys[slot];
        auto& vcache = values[slot];
        if (position == 0) { kcache.clear(); vcache.clear(); }
        require(position == int(kcache.size()) && position < context, "Bad KV position.");
        auto inp = norm.normalize(state);
        auto q = query.project(inp);
        auto k = key.project(inp);
        auto v = value.project(inp);
        rotateLlama(q, position, ropeFreqs);
        rotateLlama(k, position, ropeFreqs);
        kcache.push_back(std::move(k));
        vcache.push_back(std::move(v));

        Values attn(width, 0.0f);
        const float scale = 1.0f / std::sqrt(float(groupWidth));
        const int ratio = heads / kvHeads;
        for (int h = 0; h < heads; ++h) {
            const int qBase = h * groupWidth;
            const int kBase = (h / ratio) * groupWidth;
            Values scores(position + 1, 0.0f);
            for (int t = 0; t <= position; ++t) {
                float dot = 0.0f;
                for (int i = 0; i < groupWidth; ++i) dot += q[qBase + i] * kcache[t][kBase + i];
                scores[t] = dot * scale;
            }
            const float mx = *std::max_element(scores.begin(), scores.end());
            float sum = 0.0f;
            for (float& s : scores) { s = std::exp(s - mx); sum += s; }
            for (int t = 0; t <= position; ++t) {
                const float w = scores[t] / sum;
                for (int i = 0; i < groupWidth; ++i) attn[qBase + i] += w * vcache[t][kBase + i];
            }
        }
        auto proj = output.project(attn);
        for (int i = 0; i < width; ++i) state[i] += proj[i];

        auto norm2 = postNorm.normalize(state);
        auto g = gate.project(norm2);
        auto u = up.project(norm2);
        for (size_t i = 0; i < g.size(); ++i) g[i] *= u[i] / (1.0f + std::exp(-g[i]));
        auto downOut = down.project(g);
        for (int i = 0; i < width; ++i) state[i] += downOut[i];
    }
};

int main(int argc, char** argv) try {
    require(argc == 2, "Usage: llama70b_pipe_worker <shard-file>");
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

    Tensor ropeFreqs(shard, shardBytes, groupWidth / 2);
    const float* ropePtr = reinterpret_cast<const float*>(ropeFreqs.data);

    std::vector<Layer> layers;
    layers.reserve(end - begin);
    for (int i = begin; i < end; ++i) layers.emplace_back(shard, shardBytes);

    Tensor inputEmbd, finalNorm, outputHead;
    if (begin == 0) inputEmbd = Tensor(shard, shardBytes, width, vocabulary);
    if (end == layerCount) {
        finalNorm = Tensor(shard, shardBytes, width);
        outputHead = Tensor(shard, shardBytes, width, vocabulary);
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
            if (inputEmbd.bits == 4)
                dequantize_row_q4_K(inputEmbd.data + size_t(token) * inputEmbd.stride, state.data(), width);
            else
                dequantize_row_q6_K(inputEmbd.data + size_t(token) * inputEmbd.stride, state.data(), width);
        } else {
            require(fread(state.data(), sizeof(float), width, stdin) == width, "Short hidden read.");
        }

        for (auto& layer : layers) layer.forward(state, static_cast<int>(slot), static_cast<int>(position), ropePtr);
        if (end == layerCount && emit) state = outputHead.project(finalNorm.normalize(state));
        for (float v : state) require(std::isfinite(v), "Non-finite output.");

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
