// qwen4_shard_worker.cpp
// Pure-C++ physical shard worker for Qwen4-35B-A3B (qwen4exp).
// Supports:
//   - Quantization dtypes: F32 (0), F16 (1), Q5_0 (6), Q4_K (12), Q6_K (14), BF16 (30)
//   - Hyper-Connections (hc=4, low_rank=256, 8192-wide residual stream)
//   - Hybrid Linear Gated DeltaNet / SSM (3/4 layers, sigmoid output gate per qwen4exp.cpp:775)
//   - Full GQA Attention (16/2 heads, every 4th layer, RoPE base 1e7)
//   - Sparse MoE (256 experts, top-8 active per token, softmax routing + sigmoid-gated shared expert)
//   - PLE injection hook on layer 1 (receives 2048-float embedding from qwen4_ngram_worker!)
//
// Compile:
//   g++ -O3 -ffp-contract=off -fopenmp -Wall -Wextra -Werror qwen4_shard_worker.cpp -o qwen4_shard_worker
//
// Protocol (little-endian binary over stdin/stdout):
//   Stage 0 (layers [0, split)):
//     in : uint32 pos + uint32 emit + uint32 tok_id + 2048*f32 ple_emb (8192B)
//     out: uint32 peak_rss_kb + 8192*f32 res_hc (32768B)
//   Stage 1 (layers [split, 40) + output head):
//     in : uint32 pos + uint32 emit + 8192*f32 res_hc (32768B)
//     out: uint32 peak_rss_kb + (emit ? 248320*f32 logits : 0B)

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <string>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>
#include <unordered_map>
#include <utility>
#include <vector>

static constexpr int N_EMBD = 2048;
static constexpr int HC = 4;
static constexpr int HC_DIM = N_EMBD * HC;          // 8192
static constexpr int HC_LR = 256;
static constexpr int N_VOCAB = 248320;
static constexpr int N_TRUNK = 40;                  // blk.0 .. blk.39 (blk.40 is MTP)
static constexpr int N_EXPERTS = 256;
static constexpr int N_EXP_USED = 8;
static constexpr int EXP_FFN = 512;
static constexpr int FULL_ATTN_INTERVAL = 4;
static constexpr int PLE_LAYER = 1;
static constexpr int PLE_DIM = 2048;                // 16 heads * 128

// Linear SSM (Gated DeltaNet)
static constexpr int SSM_K_HEADS = 16;
static constexpr int SSM_V_HEADS = 32;
static constexpr int SSM_D_STATE = 128;
static constexpr int SSM_D_INNER = SSM_V_HEADS * SSM_D_STATE;          // 4096
static constexpr int SSM_QKV_DIM = 2 * SSM_K_HEADS * SSM_D_STATE + SSM_D_INNER;  // 8192
static constexpr int SSM_CONV_K = 4;

// Full GQA Attention
static constexpr int ATTN_Q_HEADS = 16;
static constexpr int ATTN_KV_HEADS = 2;
static constexpr int ATTN_HEAD_DIM = 256;
static constexpr int ATTN_Q_DIM = ATTN_Q_HEADS * ATTN_HEAD_DIM;        // 4096
static constexpr int ATTN_KV_DIM = ATTN_KV_HEADS * ATTN_HEAD_DIM;      // 512
static constexpr int ROPE_DIM = 64;
static constexpr float ROPE_BASE = 10000000.0f;
static constexpr float RMS_EPS = 1e-6f;
static constexpr int MAX_CTX = 2048;
static constexpr int MAX_SLOTS = 8;

struct TensorRec {
    std::vector<uint64_t> dims;
    int dtype = 0;
    size_t offset = 0;
    size_t bytes = 0;
};

static inline float f16_to_f32(uint16_t h) {
    uint32_t s = (uint32_t)(h & 0x8000u) << 16;
    uint32_t e = (h >> 10) & 0x1fu;
    uint32_t m = h & 0x03ffu;
    uint32_t f;
    if (e == 0) {
        if (m == 0) f = s;
        else {
            e = 1;
            while ((m & 0x0400u) == 0) { m <<= 1; --e; }
            m &= 0x03ffu;
            f = s | ((e + 112u) << 23) | (m << 13);
        }
    } else if (e == 31) {
        f = s | 0x7f800000u | (m << 13);
    } else {
        f = s | ((e + 112u) << 23) | (m << 13);
    }
    float out;
    std::memcpy(&out, &f, 4);
    return out;
}

static inline float bf16_to_f32(uint16_t b) {
    uint32_t f = (uint32_t)b << 16;
    float out;
    std::memcpy(&out, &f, 4);
    return out;
}

static inline void get_scale_min_k4(int j, const uint8_t *q, uint8_t &d, uint8_t &m) {
    if (j < 4) {
        d = q[j] & 63;
        m = q[j + 4] & 63;
    } else {
        d = (q[j + 4] & 0x0F) | ((q[j - 4] >> 6) << 4);
        m = (q[j + 4] >> 4) | ((q[j - 0] >> 6) << 4);
    }
}

static float dot_row(const uint8_t *row, int dtype, const float *x, int n) {
    if (dtype == 0) {
        const float *w = reinterpret_cast<const float *>(row);
        float sum = 0.0f;
        for (int i = 0; i < n; ++i) sum += w[i] * x[i];
        return sum;
    }
    if (dtype == 1) {
        const uint16_t *w = reinterpret_cast<const uint16_t *>(row);
        float sum = 0.0f;
        for (int i = 0; i < n; ++i) sum += f16_to_f32(w[i]) * x[i];
        return sum;
    }
    if (dtype == 30) {
        const uint16_t *w = reinterpret_cast<const uint16_t *>(row);
        float sum = 0.0f;
        for (int i = 0; i < n; ++i) sum += bf16_to_f32(w[i]) * x[i];
        return sum;
    }
    if (dtype == 12) {
        // Q4_K: 256 elems / 144 bytes per block
        const int nb = n / 256;
        float sum = 0.0f;
        for (int i = 0; i < nb; ++i) {
            const uint8_t *blk = row + i * 144;
            uint16_t dh, dmh;
            std::memcpy(&dh, blk, 2);
            std::memcpy(&dmh, blk + 2, 2);
            const float d = f16_to_f32(dh);
            const float dmin = f16_to_f32(dmh);
            const uint8_t *scales = blk + 4;
            const uint8_t *q = blk + 16;
            const float *xb = x + i * 256;
            int is = 0;
            for (int j = 0; j < 256; j += 64) {
                uint8_t sc, m;
                get_scale_min_k4(is, scales, sc, m);
                const float d1 = d * sc, m1 = dmin * m;
                get_scale_min_k4(is + 1, scales, sc, m);
                const float d2 = d * sc, m2 = dmin * m;
                for (int l = 0; l < 32; ++l) sum += (d1 * (q[l] & 0x0F) - m1) * xb[j + l];
                for (int l = 0; l < 32; ++l) sum += (d2 * (q[l] >> 4) - m2) * xb[j + 32 + l];
                q += 32;
                is += 2;
            }
        }
        return sum;
    }
    if (dtype == 14) {
        // Q6_K: 256 elems / 210 bytes per block
        const int nb = n / 256;
        float sum = 0.0f;
        for (int i = 0; i < nb; ++i) {
            const uint8_t *blk = row + i * 210;
            const uint8_t *ql = blk;
            const uint8_t *qh = blk + 128;
            const int8_t *sc = reinterpret_cast<const int8_t *>(blk + 192);
            uint16_t dh;
            std::memcpy(&dh, blk + 208, 2);
            const float d = f16_to_f32(dh);
            const float *xb = x + i * 256;
            for (int n0 = 0; n0 < 256; n0 += 128) {
                for (int l = 0; l < 32; ++l) {
                    const int is = l / 16;
                    const int8_t q1 = (int8_t)((ql[l + 0] & 0xF) | (((qh[l] >> 0) & 3) << 4)) - 32;
                    const int8_t q2 = (int8_t)((ql[l + 32] & 0xF) | (((qh[l] >> 2) & 3) << 4)) - 32;
                    const int8_t q3 = (int8_t)((ql[l + 0] >> 4) | (((qh[l] >> 4) & 3) << 4)) - 32;
                    const int8_t q4 = (int8_t)((ql[l + 32] >> 4) | (((qh[l] >> 6) & 3) << 4)) - 32;
                    sum += (d * sc[is + 0] * q1) * xb[n0 + l + 0];
                    sum += (d * sc[is + 2] * q2) * xb[n0 + l + 32];
                    sum += (d * sc[is + 4] * q3) * xb[n0 + l + 64];
                    sum += (d * sc[is + 6] * q4) * xb[n0 + l + 96];
                }
                ql += 64; qh += 32; sc += 8;
            }
        }
        return sum;
    }
    std::fprintf(stderr, "unsupported dot dtype %d\n", dtype);
    std::exit(2);
}

static size_t row_bytes(int dtype, int n) {
    if (dtype == 0) return (size_t)n * 4;
    if (dtype == 1 || dtype == 30) return (size_t)n * 2;
    if (dtype == 12) return (size_t)(n / 256) * 144;
    if (dtype == 14) return (size_t)(n / 256) * 210;
    std::fprintf(stderr, "unsupported row_bytes dtype %d\n", dtype);
    std::exit(2);
}

static void matvec(const uint8_t *base, const TensorRec &t, const float *x, float *y, int out_rows, int in_cols, size_t slice_off = 0) {
    const size_t rb = row_bytes(t.dtype, in_cols);
    const uint8_t *ptr = base + t.offset + slice_off;
    #pragma omp parallel for schedule(static) if(out_rows >= 256)
    for (int r = 0; r < out_rows; ++r) {
        y[r] = dot_row(ptr + (size_t)r * rb, t.dtype, x, in_cols);
    }
}

static inline float silu(float x) { return x / (1.0f + std::exp(-x)); }
static inline float sigmoid(float x) { return 1.0f / (1.0f + std::exp(-x)); }
static inline float softplus(float x) { return x > 20.0f ? x : std::log1p(std::exp(x)); }

static void rms_norm(const float *x, const float *w, float *out, int n, float eps = RMS_EPS) {
    float ss = 0.0f;
    for (int i = 0; i < n; ++i) ss += x[i] * x[i];
    const float scale = 1.0f / std::sqrt(ss / (float)n + eps);
    for (int i = 0; i < n; ++i) out[i] = x[i] * scale * w[i];
}

// Parse JSON shard header produced by extract_qwen4_shards.py (minimal, zero external deps).
static std::unordered_map<std::string, TensorRec> parse_hdr(const std::string &path) {
    FILE *f = std::fopen(path.c_str(), "rb");
    if (!f) { std::perror("open hdr"); std::exit(1); }
    std::fseek(f, 0, SEEK_END);
    long sz = std::ftell(f);
    std::fseek(f, 0, SEEK_SET);
    std::string s((size_t)sz, '\0');
    if (std::fread(&s[0], 1, (size_t)sz, f) != (size_t)sz) { std::perror("read hdr"); std::exit(1); }
    std::fclose(f);

    std::unordered_map<std::string, TensorRec> out;
    size_t pos = 0;
    while ((pos = s.find("\"name\": \"", pos)) != std::string::npos) {
        pos += 9;
        size_t end = s.find('"', pos);
        std::string name = s.substr(pos, end - pos);
        TensorRec rec;
        size_t dp = s.find("\"dims\": [", end);
        size_t de = s.find(']', dp);
        std::string dims_s = s.substr(dp + 9, de - (dp + 9));
        size_t p = 0;
        while (p < dims_s.size()) {
            while (p < dims_s.size() && (dims_s[p] == ' ' || dims_s[p] == ',')) ++p;
            if (p >= dims_s.size()) break;
            rec.dims.push_back(std::strtoull(dims_s.c_str() + p, nullptr, 10));
            while (p < dims_s.size() && dims_s[p] != ',') ++p;
        }
        rec.dtype = (int)std::strtol(s.c_str() + s.find("\"dtype\": ", de) + 9, nullptr, 10);
        rec.offset = (size_t)std::strtoull(s.c_str() + s.find("\"offset\": ", de) + 10, nullptr, 10);
        rec.bytes = (size_t)std::strtoull(s.c_str() + s.find("\"bytes\": ", de) + 9, nullptr, 10);
        out[name] = rec;
        pos = de;
    }
    return out;
}

static uint32_t peak_rss_kb() {
    struct rusage ru;
    return getrusage(RUSAGE_SELF, &ru) == 0 ? (uint32_t)ru.ru_maxrss : 0;
}

static void read_exact(void *dst, size_t n) {
    if (std::fread(dst, 1, n, stdin) != n) std::exit(0);
}

static void write_exact(const void *src, size_t n) {
    if (std::fwrite(src, 1, n, stdout) != n) std::exit(1);
}

struct ShardCtx {
    const uint8_t *base = nullptr;
    size_t size = 0;
    std::unordered_map<std::string, TensorRec> tensors;

    const TensorRec &get(const std::string &name) const {
        auto it = tensors.find(name);
        if (it == tensors.end()) {
            std::fprintf(stderr, "missing tensor: %s\n", name.c_str());
            std::exit(2);
        }
        return it->second;
    }
    bool has(const std::string &name) const { return tensors.count(name) != 0; }
    const float *f32(const std::string &name) const {
        return reinterpret_cast<const float *>(base + get(name).offset);
    }
};

static void hc_mix(const ShardCtx &sc, const float *res_hc, const std::string &norm_n,
                   const std::string &down_inj_n, const std::string &up_n,
                   float *mixed, float *inject_out) {
    const float *wn = sc.f32(norm_n);
    std::vector<float> xn(HC_DIM);
    for (int c = 0; c < HC; ++c) rms_norm(res_hc + c * N_EMBD, wn + c * N_EMBD, xn.data() + c * N_EMBD, N_EMBD);

    const TensorRec &tdi = sc.get(down_inj_n);
    const int n_out = (int)tdi.dims[1];  // HC_LR + HC (or HC_LR for output head)
    std::vector<float> lo_inj(n_out);
    matvec(sc.base, tdi, xn.data(), lo_inj.data(), n_out, HC_DIM);
    for (int i = 0; i < n_out; ++i) lo_inj[i] *= (1.0f / (float)HC);

    if (inject_out && n_out == HC_LR + HC) {
        for (int c = 0; c < HC; ++c) inject_out[c] = lo_inj[HC_LR + c];
    }
    std::vector<float> lo(HC_LR);
    for (int i = 0; i < HC_LR; ++i) lo[i] = silu(lo_inj[i]);

    std::vector<float> gate(HC_DIM);
    matvec(sc.base, sc.get(up_n), lo.data(), gate.data(), HC_DIM, HC_LR);

    std::fill(mixed, mixed + N_EMBD, 0.0f);
    for (int c = 0; c < HC; ++c) {
        for (int i = 0; i < N_EMBD; ++i) {
            mixed[i] += xn[c * N_EMBD + i] * sigmoid(gate[c * N_EMBD + i]);
        }
    }
    for (int i = 0; i < N_EMBD; ++i) mixed[i] *= (1.0f / (float)HC);
}

static void hc_combine(float *res_hc, const float *block_out, const float *inject) {
    for (int c = 0; c < HC; ++c) {
        const float w = 2.0f * sigmoid(inject[c]);
        for (int i = 0; i < N_EMBD; ++i) res_hc[c * N_EMBD + i] += block_out[i] * w;
    }
}

static void run_moe(const ShardCtx &sc, int il, const float *x, float *out) {
    const std::string p = "blk." + std::to_string(il) + ".";
    std::vector<float> router(N_EXPERTS);
    matvec(sc.base, sc.get(p + "ffn_gate_inp.weight"), x, router.data(), N_EXPERTS, N_EMBD);

    std::vector<std::pair<float, int>> top;
    top.reserve(N_EXPERTS);
    for (int e = 0; e < N_EXPERTS; ++e) top.emplace_back(router[e], e);
    std::partial_sort(top.begin(), top.begin() + N_EXP_USED, top.end(),
                      [](const auto &a, const auto &b) { return a.first > b.first; });

    float maxv = top[0].first, denom = 0.0f;
    float weights[N_EXP_USED];
    for (int k = 0; k < N_EXP_USED; ++k) {
        weights[k] = std::exp(top[k].first - maxv);
        denom += weights[k];
    }
    for (int k = 0; k < N_EXP_USED; ++k) weights[k] /= denom;

    const TensorRec &tg = sc.get(p + "ffn_gate_exps.weight");
    const TensorRec &tu = sc.get(p + "ffn_up_exps.weight");
    const TensorRec &td = sc.get(p + "ffn_down_exps.weight");
    const size_t eg_stride = (size_t)EXP_FFN * row_bytes(tg.dtype, N_EMBD);
    const size_t eu_stride = (size_t)EXP_FFN * row_bytes(tu.dtype, N_EMBD);
    const size_t ed_stride = (size_t)N_EMBD * row_bytes(td.dtype, EXP_FFN);

    std::fill(out, out + N_EMBD, 0.0f);
    std::vector<float> g(EXP_FFN), u(EXP_FFN), eo(N_EMBD);
    for (int k = 0; k < N_EXP_USED; ++k) {
        const int e = top[k].second;
        matvec(sc.base, tg, x, g.data(), EXP_FFN, N_EMBD, (size_t)e * eg_stride);
        matvec(sc.base, tu, x, u.data(), EXP_FFN, N_EMBD, (size_t)e * eu_stride);
        for (int i = 0; i < EXP_FFN; ++i) g[i] = silu(g[i]) * u[i];
        matvec(sc.base, td, g.data(), eo.data(), N_EMBD, EXP_FFN, (size_t)e * ed_stride);
        for (int i = 0; i < N_EMBD; ++i) out[i] += weights[k] * eo[i];
    }

    // Shared expert with sigmoid gate
    if (sc.has(p + "ffn_up_shexp.weight")) {
        matvec(sc.base, sc.get(p + "ffn_gate_shexp.weight"), x, g.data(), EXP_FFN, N_EMBD);
        matvec(sc.base, sc.get(p + "ffn_up_shexp.weight"), x, u.data(), EXP_FFN, N_EMBD);
        for (int i = 0; i < EXP_FFN; ++i) g[i] = silu(g[i]) * u[i];
        matvec(sc.base, sc.get(p + "ffn_down_shexp.weight"), g.data(), eo.data(), N_EMBD, EXP_FFN);
        float sg = dot_row(sc.base + sc.get(p + "ffn_gate_inp_shexp.weight").offset,
                           sc.get(p + "ffn_gate_inp_shexp.weight").dtype, x, N_EMBD);
        sg = sigmoid(sg);
        for (int i = 0; i < N_EMBD; ++i) out[i] += sg * eo[i];
    }
}

int main(int argc, char **argv) {
    if (argc != 5) {
        std::fprintf(stderr, "usage: %s <shard.bin> <shard.bin.hdr> <layer_start> <layer_end>\n", argv[0]);
        return 2;
    }
    const std::string bin_path = argv[1];
    const std::string hdr_path = argv[2];
    const int layer_start = std::atoi(argv[3]);
    const int layer_end = std::atoi(argv[4]);
    const bool is_first = (layer_start == 0);
    const bool is_last = (layer_end >= N_TRUNK);

    int fd = open(bin_path.c_str(), O_RDONLY);
    if (fd < 0) { std::perror("open shard"); return 1; }
    struct stat st;
    if (fstat(fd, &st) != 0) { std::perror("fstat"); close(fd); return 1; }
    ShardCtx sc;
    sc.size = (size_t)st.st_size;
    sc.base = (const uint8_t *)mmap(nullptr, sc.size, PROT_READ, MAP_SHARED, fd, 0);
    if (sc.base == MAP_FAILED) { std::perror("mmap"); close(fd); return 1; }
    sc.tensors = parse_hdr(hdr_path);

    // Persistent recurrent SSM state & attention KV cache (only for layers owned by this shard)
    std::vector<std::vector<std::vector<float>>> conv_states(MAX_SLOTS, std::vector<std::vector<float>>(N_TRUNK));
    std::vector<std::vector<std::vector<float>>> ssm_states(MAX_SLOTS, std::vector<std::vector<float>>(N_TRUNK));
    std::vector<std::vector<std::vector<float>>> k_caches(MAX_SLOTS, std::vector<std::vector<float>>(N_TRUNK));
    std::vector<std::vector<std::vector<float>>> v_caches(MAX_SLOTS, std::vector<std::vector<float>>(N_TRUNK));
    for (int sl = 0; sl < MAX_SLOTS; ++sl) {
        for (int il = layer_start; il < std::min(layer_end, N_TRUNK); ++il) {
            if ((il + 1) % FULL_ATTN_INTERVAL != 0) {
                conv_states[sl][il].assign((SSM_CONV_K - 1) * SSM_QKV_DIM, 0.0f);
                ssm_states[sl][il].assign((size_t)SSM_V_HEADS * SSM_D_STATE * SSM_D_STATE, 0.0f);
            } else {
                k_caches[sl][il].assign((size_t)MAX_CTX * ATTN_KV_DIM, 0.0f);
                v_caches[sl][il].assign((size_t)MAX_CTX * ATTN_KV_DIM, 0.0f);
            }
        }
    }

    std::vector<float> res_hc(HC_DIM), mixed(N_EMBD), blk_out(N_EMBD), ffn_out(N_EMBD);
    std::vector<float> ple_emb(PLE_DIM), logits(N_VOCAB);
    // Per-slot PLE dilated causal conv history for layer 1: (kern-1)*dilation = 9 frames of HC_DIM
    static constexpr int PLE_KERN = 4, PLE_DIL = 3, PLE_HIST = (PLE_KERN - 1) * PLE_DIL;
    std::vector<std::vector<float>> ple_conv_hists(MAX_SLOTS);
    for (int sl = 0; sl < MAX_SLOTS; ++sl) ple_conv_hists[sl].assign(is_first ? (size_t)PLE_HIST * HC_DIM : 0, 0.0f);
    float inject[HC];

    while (true) {
        uint32_t slot = 0, pos = 0, emit = 0;
        if (std::fread(&slot, 4, 1, stdin) != 1) break;
        read_exact(&pos, 4);
        read_exact(&emit, 4);
        if (slot >= (uint32_t)MAX_SLOTS || pos >= (uint32_t)MAX_CTX) {
            std::fprintf(stderr, "invalid slot=%u pos=%u\n", slot, pos);
            return 2;
        }
        auto &conv_state = conv_states[slot];
        auto &ssm_state = ssm_states[slot];
        auto &k_cache = k_caches[slot];
        auto &v_cache = v_caches[slot];
        auto &ple_conv_hist = ple_conv_hists[slot];
        if (is_first) {
            uint32_t tok = 0;
            read_exact(&tok, 4);
            read_exact(ple_emb.data(), PLE_DIM * sizeof(float));
            const TensorRec &te = sc.get("token_embd.weight");
            const size_t rb = row_bytes(te.dtype, N_EMBD);
            const uint8_t *row = sc.base + te.offset + (size_t)tok * rb;
            // Dequantize token embedding row directly into HC streams
            std::vector<float> emb(N_EMBD);
            if (te.dtype == 12) {
                for (int i = 0; i < N_EMBD / 256; ++i) {
                    const uint8_t *b = row + i * 144;
                    uint16_t dh, dmh;
                    std::memcpy(&dh, b, 2); std::memcpy(&dmh, b + 2, 2);
                    const float d = f16_to_f32(dh), dmin = f16_to_f32(dmh);
                    const uint8_t *scales = b + 4, *q = b + 16;
                    int is = 0;
                    for (int j = 0; j < 256; j += 64) {
                        uint8_t s1, m1, s2, m2;
                        get_scale_min_k4(is, scales, s1, m1);
                        get_scale_min_k4(is + 1, scales, s2, m2);
                        for (int l = 0; l < 32; ++l) {
                            emb[i * 256 + j + l] = d * s1 * (q[l] & 0x0F) - dmin * m1;
                            emb[i * 256 + j + 32 + l] = d * s2 * (q[l] >> 4) - dmin * m2;
                        }
                        q += 32; is += 2;
                    }
                }
            }
            for (int c = 0; c < HC; ++c) std::memcpy(res_hc.data() + c * N_EMBD, emb.data(), N_EMBD * sizeof(float));
        } else {
            read_exact(res_hc.data(), HC_DIM * sizeof(float));
        }

        for (int il = layer_start; il < std::min(layer_end, N_TRUNK); ++il) {
            const std::string p = "blk." + std::to_string(il) + ".";
            if (il == PLE_LAYER && is_first && sc.has(p + "ple_key.weight")) {
                // Exact PLE fusion (qwen4exp.cpp:1793-1875)
                std::vector<float> pkey(HC_DIM), pval(N_EMBD), pkn(HC_DIM), pqn(HC_DIM), pgated(HC_DIM), pnorm(HC_DIM);
                matvec(sc.base, sc.get(p + "ple_key.weight"), ple_emb.data(), pkey.data(), HC_DIM, PLE_DIM);
                matvec(sc.base, sc.get(p + "ple_value.weight"), ple_emb.data(), pval.data(), N_EMBD, PLE_DIM);
                const float *w_nk = sc.f32(p + "ple_norm_key.weight");
                const float *w_nq = sc.f32(p + "ple_norm_query.weight");
                const float *w_nc = sc.f32(p + "ple_norm_conv.weight");
                const float inv_sq = 1.0f / std::sqrt((float)N_EMBD);
                for (int c = 0; c < HC; ++c) {
                    rms_norm(pkey.data() + c * N_EMBD, w_nk + c * N_EMBD, pkn.data() + c * N_EMBD, N_EMBD);
                    rms_norm(res_hc.data() + c * N_EMBD, w_nq + c * N_EMBD, pqn.data() + c * N_EMBD, N_EMBD);
                    float s = 0.0f;
                    for (int i = 0; i < N_EMBD; ++i) s += pkn[c * N_EMBD + i] * pqn[c * N_EMBD + i];
                    s *= inv_sq;
                    const float mag = std::sqrt(std::max(std::fabs(s), 1e-6f));
                    const float gate = sigmoid((s >= 0.0f ? 1.0f : -1.0f) * mag);
                    for (int i = 0; i < N_EMBD; ++i) pgated[c * N_EMBD + i] = pval[i] * gate;
                    rms_norm(pgated.data() + c * N_EMBD, w_nc + c * N_EMBD, pnorm.data() + c * N_EMBD, N_EMBD);
                }
                const uint16_t *cw = reinterpret_cast<const uint16_t *>(sc.base + sc.get(p + "ple_conv1d.weight").offset);
                for (int ch = 0; ch < HC_DIM; ++ch) {
                    float acc = f16_to_f32(cw[ch * PLE_KERN + (PLE_KERN - 1)]) * pnorm[ch];
                    for (int k = 0; k < PLE_KERN - 1; ++k) {
                        const int hist_idx = PLE_HIST - (PLE_KERN - 1 - k) * PLE_DIL;
                        acc += f16_to_f32(cw[ch * PLE_KERN + k]) * ple_conv_hist[(size_t)hist_idx * HC_DIM + ch];
                    }
                    // qwen4exp.cpp:1876 -> hidden + gated_value + silu(conv_out)
                    res_hc[ch] += pgated[ch] + silu(acc);
                }
                // Shift causal conv history left by 1 frame and store pnorm at the tail
                std::memmove(ple_conv_hist.data(), ple_conv_hist.data() + HC_DIM, (size_t)(PLE_HIST - 1) * HC_DIM * sizeof(float));
                std::memcpy(ple_conv_hist.data() + (size_t)(PLE_HIST - 1) * HC_DIM, pnorm.data(), HC_DIM * sizeof(float));
            }
            hc_mix(sc, res_hc.data(), p + "hc_attn_norm.weight", p + "hc_attn_down_inject.weight", p + "hc_attn_up.weight", mixed.data(), inject);

            if ((il + 1) % FULL_ATTN_INTERVAL != 0) {
                // Linear Gated DeltaNet SSM layer
                std::vector<float> qkvz(SSM_QKV_DIM + SSM_D_INNER);
                matvec(sc.base, sc.get(p + "attn_qkv_gate.weight"), mixed.data(), qkvz.data(), SSM_QKV_DIM + SSM_D_INNER, N_EMBD);
                std::vector<float> ba(2 * SSM_V_HEADS);
                matvec(sc.base, sc.get(p + "ssm_beta_alpha.weight"), mixed.data(), ba.data(), 2 * SSM_V_HEADS, N_EMBD);

                const float *conv_w = sc.f32(p + "ssm_conv1d.weight");
                std::vector<float> qkv(SSM_QKV_DIM);
                auto &cs = conv_state[il];
                for (int ch = 0; ch < SSM_QKV_DIM; ++ch) {
                    float acc = conv_w[ch * SSM_CONV_K + (SSM_CONV_K - 1)] * qkvz[ch];
                    for (int k = 0; k < SSM_CONV_K - 1; ++k) acc += conv_w[ch * SSM_CONV_K + k] * cs[k * SSM_QKV_DIM + ch];
                    for (int k = 0; k < SSM_CONV_K - 2; ++k) cs[k * SSM_QKV_DIM + ch] = cs[(k + 1) * SSM_QKV_DIM + ch];
                    cs[(SSM_CONV_K - 2) * SSM_QKV_DIM + ch] = qkvz[ch];
                    qkv[ch] = silu(acc);
                }

                // L2 normalize Q and K per head
                for (int h = 0; h < SSM_K_HEADS; ++h) {
                    float *q = qkv.data() + h * SSM_D_STATE;
                    float *k = qkv.data() + (SSM_K_HEADS + h) * SSM_D_STATE;
                    float qs = RMS_EPS, ks = RMS_EPS;
                    for (int d = 0; d < SSM_D_STATE; ++d) { qs += q[d] * q[d]; ks += k[d] * k[d]; }
                    const float qi = 1.0f / std::sqrt(qs), ki = 1.0f / std::sqrt(ks);
                    for (int d = 0; d < SSM_D_STATE; ++d) { q[d] *= qi; k[d] *= ki; }
                }

                const float *ssm_a = sc.f32(p + "ssm_a");
                const float *ssm_dt = sc.f32(p + "ssm_dt.bias");
                const float *ssm_norm = sc.f32(p + "ssm_norm.weight");
                const float *z = qkvz.data() + SSM_QKV_DIM;
                std::vector<float> ssm_y(SSM_D_INNER);
                const float q_scale = 1.0f / std::sqrt((float)SSM_D_STATE);
                for (int vh = 0; vh < SSM_V_HEADS; ++vh) {
                    const int kh = vh % SSM_K_HEADS;  // ggml gated_delta_net: iq1 = iv1 % neq1 (no repeat_interleave in qwen4exp)
                    const float beta = sigmoid(ba[vh]);
                    const float decay = std::exp(softplus(ba[SSM_V_HEADS + vh] + ssm_dt[vh]) * ssm_a[vh]);
                    const float *q = qkv.data() + kh * SSM_D_STATE;
                    const float *k = qkv.data() + (SSM_K_HEADS + kh) * SSM_D_STATE;
                    const float *v = qkv.data() + 2 * SSM_K_HEADS * SSM_D_STATE + vh * SSM_D_STATE;
                    float *S = ssm_state[il].data() + (size_t)vh * SSM_D_STATE * SSM_D_STATE;
                    float *yh = ssm_y.data() + vh * SSM_D_STATE;
                    for (int j = 0; j < SSM_D_STATE; ++j) {
                        float pred = 0.0f;
                        for (int i = 0; i < SSM_D_STATE; ++i) { S[j * SSM_D_STATE + i] *= decay; pred += S[j * SSM_D_STATE + i] * k[i]; }
                        const float delta = (v[j] - pred) * beta;
                        float outv = 0.0f;
                        for (int i = 0; i < SSM_D_STATE; ++i) { S[j * SSM_D_STATE + i] += k[i] * delta; outv += S[j * SSM_D_STATE + i] * q[i]; }
                        yh[j] = outv * q_scale;
                    }
                    // Gated RMSNorm with SIGMOID (qwen4exp.cpp:775)
                    std::vector<float> yn(SSM_D_STATE);
                    rms_norm(yh, ssm_norm, yn.data(), SSM_D_STATE);
                    for (int j = 0; j < SSM_D_STATE; ++j) yh[j] = yn[j] * sigmoid(z[vh * SSM_D_STATE + j]);
                }
                matvec(sc.base, sc.get(p + "ssm_out.weight"), ssm_y.data(), blk_out.data(), N_EMBD, SSM_D_INNER);
            } else {
                // Full GQA Attention layer (qwen4exp.cpp:1345-1414)
                // attn_q.weight packs [Q (256) | gate (256)] per head -> 16 * 512 = 8192 rows!
                std::vector<float> q_full(ATTN_Q_DIM * 2), q(ATTN_Q_DIM), q_gate(ATTN_Q_DIM), k(ATTN_KV_DIM), v(ATTN_KV_DIM);
                matvec(sc.base, sc.get(p + "attn_q.weight"), mixed.data(), q_full.data(), ATTN_Q_DIM * 2, N_EMBD);
                matvec(sc.base, sc.get(p + "attn_k.weight"), mixed.data(), k.data(), ATTN_KV_DIM, N_EMBD);
                matvec(sc.base, sc.get(p + "attn_v.weight"), mixed.data(), v.data(), ATTN_KV_DIM, N_EMBD);
                for (int h = 0; h < ATTN_Q_HEADS; ++h) {
                    std::memcpy(q.data() + h * ATTN_HEAD_DIM, q_full.data() + h * ATTN_HEAD_DIM * 2, ATTN_HEAD_DIM * sizeof(float));
                    std::memcpy(q_gate.data() + h * ATTN_HEAD_DIM, q_full.data() + h * ATTN_HEAD_DIM * 2 + ATTN_HEAD_DIM, ATTN_HEAD_DIM * sizeof(float));
                }
                const float *qn = sc.f32(p + "attn_q_norm.weight"), *kn = sc.f32(p + "attn_k_norm.weight");
                for (int h = 0; h < ATTN_Q_HEADS; ++h) rms_norm(q.data() + h * ATTN_HEAD_DIM, qn, q.data() + h * ATTN_HEAD_DIM, ATTN_HEAD_DIM);
                for (int h = 0; h < ATTN_KV_HEADS; ++h) rms_norm(k.data() + h * ATTN_HEAD_DIM, kn, k.data() + h * ATTN_HEAD_DIM, ATTN_HEAD_DIM);
                // Partial NeoX RoPE on first ROPE_DIM elements
                for (int i = 0; i < ROPE_DIM / 2; ++i) {
                    const float freq = 1.0f / std::pow(ROPE_BASE, (float)(2 * i) / (float)ROPE_DIM);
                    const float ca = std::cos((float)pos * freq), sa = std::sin((float)pos * freq);
                    for (int h = 0; h < ATTN_Q_HEADS; ++h) {
                        float *x = q.data() + h * ATTN_HEAD_DIM;
                        float a = x[i], b = x[i + ROPE_DIM / 2];
                        x[i] = a * ca - b * sa; x[i + ROPE_DIM / 2] = a * sa + b * ca;
                    }
                    for (int h = 0; h < ATTN_KV_HEADS; ++h) {
                        float *x = k.data() + h * ATTN_HEAD_DIM;
                        float a = x[i], b = x[i + ROPE_DIM / 2];
                        x[i] = a * ca - b * sa; x[i + ROPE_DIM / 2] = a * sa + b * ca;
                    }
                }
                const size_t p_off = (size_t)pos * ATTN_KV_DIM;
                std::memcpy(k_cache[il].data() + p_off, k.data(), ATTN_KV_DIM * sizeof(float));
                std::memcpy(v_cache[il].data() + p_off, v.data(), ATTN_KV_DIM * sizeof(float));

                std::vector<float> ao(ATTN_Q_DIM, 0.0f);
                const float inv_s = 1.0f / std::sqrt((float)ATTN_HEAD_DIM);
                for (int h = 0; h < ATTN_Q_HEADS; ++h) {
                    const int kvh = h * ATTN_KV_HEADS / ATTN_Q_HEADS;
                    std::vector<float> scores(pos + 1);
                    float mx = -1e30f;
                    for (uint32_t t = 0; t <= pos; ++t) {
                        const float *kt = k_cache[il].data() + (size_t)t * ATTN_KV_DIM + kvh * ATTN_HEAD_DIM;
                        float dp = 0.0f;
                        for (int d = 0; d < ATTN_HEAD_DIM; ++d) dp += q[h * ATTN_HEAD_DIM + d] * kt[d];
                        scores[t] = dp * inv_s;
                        mx = std::max(mx, scores[t]);
                    }
                    float sm = 0.0f;
                    for (uint32_t t = 0; t <= pos; ++t) { scores[t] = std::exp(scores[t] - mx); sm += scores[t]; }
                    for (uint32_t t = 0; t <= pos; ++t) {
                        const float w = scores[t] / sm;
                        const float *vt = v_cache[il].data() + (size_t)t * ATTN_KV_DIM + kvh * ATTN_HEAD_DIM;
                        for (int d = 0; d < ATTN_HEAD_DIM; ++d) ao[h * ATTN_HEAD_DIM + d] += w * vt[d];
                    }
                }
                // Per-head sigmoid output gate (qwen4exp.cpp:1404-1407)
                for (int i = 0; i < ATTN_Q_DIM; ++i) ao[i] *= sigmoid(q_gate[i]);
                matvec(sc.base, sc.get(p + "attn_output.weight"), ao.data(), blk_out.data(), N_EMBD, ATTN_Q_DIM);
            }
            hc_combine(res_hc.data(), blk_out.data(), inject);

            hc_mix(sc, res_hc.data(), p + "hc_ffn_norm.weight", p + "hc_ffn_down_inject.weight", p + "hc_ffn_up.weight", mixed.data(), inject);
            run_moe(sc, il, mixed.data(), ffn_out.data());
            hc_combine(res_hc.data(), ffn_out.data(), inject);
        }

        const uint32_t peak = peak_rss_kb();
        write_exact(&peak, 4);
        if (!is_last) {
            write_exact(res_hc.data(), HC_DIM * sizeof(float));
        } else if (emit) {
            hc_mix(sc, res_hc.data(), "output_hc_norm.weight", "output_hc_down.weight", "output_hc_up.weight", mixed.data(), nullptr);
            matvec(sc.base, sc.get("output.weight"), mixed.data(), logits.data(), N_VOCAB, N_EMBD);
            write_exact(logits.data(), N_VOCAB * sizeof(float));
        }
        std::fflush(stdout);
    }
    munmap((void *)sc.base, sc.size);
    close(fd);
    return 0;
}
