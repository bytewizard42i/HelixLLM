// qwen4_ngram_worker.cpp
// Pure-lookup shard worker for Qwen4-35B-A3B (qwen4exp) per_layer_token_embd.weight.
// Holds 13.113 GiB (39% of the entire model) with ZERO matrix multiplication and NO AVX2 requirement.
// Protocol (little-endian):
//   stdin : 3 x int32 token context [t_cur, t_prev1, t_prev2] (-1 for missing)
//   stdout: uint32 peak_rss_kb + 2048 x float32 (16 PLE heads x 128 dims = 8192 bytes)

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <unistd.h>

static constexpr int N_GRAM = 3;
static constexpr int HEADS_PER_GRAM = 8;
static constexpr int N_HEADS = (N_GRAM - 1) * HEADS_PER_GRAM;  // 16
static constexpr int HEAD_DIM = 128;
static constexpr int Q5_0_BLOCKS_PER_ROW = HEAD_DIM / 32;      // 4
static constexpr size_t Q5_0_BLOCK_BYTES = 22;                 // f16 d + 4B qh + 16B qs
static constexpr size_t ROW_BYTES = Q5_0_BLOCKS_PER_ROW * Q5_0_BLOCK_BYTES;  // 88 bytes
static constexpr int32_t EOS_TOKEN = 248044;
static constexpr uint64_t PLE_ROWS = 160003584ULL;

static const uint64_t PLE_MULT[N_GRAM] = {
    23703573157769ULL, 20109073645365ULL, 8052911324071ULL
};
static const uint64_t PLE_OFFSETS[N_HEADS] = {
    0ULL, 10000019ULL, 20000098ULL, 30000201ULL,
    40000322ULL, 50000461ULL, 60000602ULL, 70000771ULL,
    80000960ULL, 90001183ULL, 100001412ULL, 110001659ULL,
    120001912ULL, 130002173ULL, 140002444ULL, 150002747ULL
};
static const uint64_t PLE_VOCAB[N_HEADS] = {
    10000019ULL, 10000079ULL, 10000103ULL, 10000121ULL,
    10000139ULL, 10000141ULL, 10000169ULL, 10000189ULL,
    10000223ULL, 10000229ULL, 10000247ULL, 10000253ULL,
    10000261ULL, 10000271ULL, 10000303ULL, 10000339ULL
};

static float f16_to_f32(uint16_t h) {
    uint32_t s = (uint32_t)(h & 0x8000u) << 16;
    uint32_t e = (h >> 10) & 0x1fu;
    uint32_t m = h & 0x03ffu;
    uint32_t f;
    if (e == 0) {
        if (m == 0) {
            f = s;
        } else {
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

static void dequant_q5_0_row(const uint8_t *row, float *out) {
    for (int b = 0; b < Q5_0_BLOCKS_PER_ROW; ++b) {
        const uint8_t *blk = row + b * Q5_0_BLOCK_BYTES;
        uint16_t dh;
        std::memcpy(&dh, blk, 2);
        const float d = f16_to_f32(dh);
        uint32_t qh;
        std::memcpy(&qh, blk + 2, 4);
        const uint8_t *qs = blk + 6;
        float *dst = out + b * 32;
        for (int j = 0; j < 16; ++j) {
            const uint8_t xh_0 = ((qh >> (j + 0)) << 4) & 0x10;
            const uint8_t xh_1 = ((qh >> (j + 12)) & 0x10);
            const int32_t x0 = (int32_t)((qs[j] & 0x0f) | xh_0) - 16;
            const int32_t x1 = (int32_t)((qs[j] >> 4) | xh_1) - 16;
            dst[j + 0] = (float)x0 * d;
            dst[j + 16] = (float)x1 * d;
        }
    }
}

static uint32_t peak_rss_kb() {
    struct rusage ru;
    if (getrusage(RUSAGE_SELF, &ru) != 0) return 0;
    return (uint32_t)ru.ru_maxrss;
}

int main(int argc, char **argv) {
    if (argc != 2) {
        std::fprintf(stderr, "usage: %s <qwen4-ngram.bin>\n", argv[0]);
        return 2;
    }
    int fd = open(argv[1], O_RDONLY);
    if (fd < 0) {
        std::perror("open ngram bin");
        return 1;
    }
    struct stat st;
    if (fstat(fd, &st) != 0) {
        std::perror("fstat");
        close(fd);
        return 1;
    }
    const size_t expected = PLE_ROWS * ROW_BYTES;
    if ((size_t)st.st_size != expected) {
        std::fprintf(stderr, "unexpected size: got %zu, expected %zu\n", (size_t)st.st_size, expected);
        close(fd);
        return 1;
    }
    const uint8_t *table = (const uint8_t *)mmap(nullptr, expected, PROT_READ, MAP_SHARED, fd, 0);
    if (table == MAP_FAILED) {
        std::perror("mmap");
        close(fd);
        return 1;
    }
    madvise((void *)table, expected, MADV_RANDOM);

    int32_t req[N_GRAM];
    float out[N_HEADS * HEAD_DIM];
    while (std::fread(req, sizeof(int32_t), N_GRAM, stdin) == N_GRAM) {
        int64_t ctx[N_GRAM];
        ctx[0] = req[0];
        bool cut = false;
        for (int s = 1; s < N_GRAM; ++s) {
            const int32_t t = cut ? -1 : req[s];
            cut = cut || t < 0 || t == EOS_TOKEN;
            ctx[s] = cut ? EOS_TOKEN : t;
        }
        for (int n = 2; n <= N_GRAM; ++n) {
            uint64_t mixed = (uint64_t)ctx[0] * PLE_MULT[0];
            for (int j = 1; j < n; ++j) {
                mixed ^= (uint64_t)ctx[j] * PLE_MULT[j];
            }
            const int base = (n - 2) * HEADS_PER_GRAM;
            for (int g = 0; g < HEADS_PER_GRAM; ++g) {
                const int h = base + g;
                const uint64_t row_idx = (mixed % PLE_VOCAB[h]) + PLE_OFFSETS[h];
                dequant_q5_0_row(table + row_idx * ROW_BYTES, out + h * HEAD_DIM);
            }
        }
        const uint32_t peak = peak_rss_kb();
        if (std::fwrite(&peak, sizeof(peak), 1, stdout) != 1 ||
            std::fwrite(out, sizeof(float), N_HEADS * HEAD_DIM, stdout) != N_HEADS * HEAD_DIM) {
            break;
        }
        std::fflush(stdout);
    }

    munmap((void *)table, expected);
    close(fd);
    return 0;
}
