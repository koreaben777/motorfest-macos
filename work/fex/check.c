#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define EACH(M) \
  M(1) M(2) M(3) M(4) M(5) M(6) M(7) M(8) M(9) M(10) M(11) M(12) M(13) M(14) M(15) M(16) \
  M(17) M(18) M(19) M(20) M(21) M(22) M(23) M(24) M(25) M(26) M(27) M(28) M(29) M(30) M(31) M(32) \
  M(33) M(34) M(35) M(36) M(37) M(38) M(39) M(40) M(41) M(42) M(43) M(44) M(45) M(46) M(47) M(48) \
  M(49) M(50) M(51) M(52) M(53) M(54) M(55) M(56) M(57) M(58) M(59) M(60) M(61) M(62) M(63) M(64)
typedef uint32_t crc_fn(const uint8_t *);
#define DECL(n) extern crc_fn old##n, new##n;
EACH(DECL)
#define PAIR(n) {old##n, new##n},
static crc_fn *crc[][2] = {EACH(PAIR)};
typedef uint64_t diff_fn(const uint8_t *, uint32_t);
#define DIFF_DECL(n) extern diff_fn diff##n;
EACH(DIFF_DECL)
#define DIFF(n) diff##n,
static diff_fn *difference[] = {EACH(DIFF)};

static uint32_t reference(const uint8_t *p, int n) {
  uint32_t value = 0;
  while (n--) {
    value ^= *p++;
    for (int j = 0; j < 8; ++j)
      value = (value >> 1) ^ ((0u - (value & 1u)) & 0xedb88320u);
  }
  return value;
}

static void check(void) {
  size_t page = getpagesize(), count = 0;
  uint8_t *map = mmap(NULL, page * 3, PROT_NONE, MAP_PRIVATE | MAP_ANON, -1, 0);
  assert(map != MAP_FAILED);
  uint8_t *p = map + page;
  assert(mprotect(p, page, PROT_READ | PROT_WRITE) == 0);
  srand(39);
  for (int r = 0; r < 8; ++r) {
    for (size_t i = 0; i < page; ++i) p[i] = rand();
    for (int n = 1; n <= 64; ++n) {
      for (size_t x = 0; x + n <= page; ++x) {
        uint32_t expected = reference(p + x, n);
        assert(crc[n - 1][0](p + x) == expected && crc[n - 1][1](p + x) == expected);
        assert(difference[n - 1](p + x, expected) == 0);
        assert(difference[n - 1](p + x, expected ^ (1u << (x % 32))) != 0);
        ++count;
      }
    }
  }
  assert(munmap(map, page * 3) == 0);
  printf("matched %zu slices, lengths 1..64\n", count);
}

typedef int run(char *, int);
extern run old_b9, new_b9, old_b15, new_b15;
static int compare(const void *p, const void *q) {
  double a = *(const double *)p, b = *(const double *)q;
  return (a > b) - (a < b);
}

static void bench(int width, run *before, run *after) {
  enum { N = 21, loops = 80000 };
  static char zeros[2048] __attribute__((aligned(128)));
  run *variants[] = {before, after};
  double series[3][N];
  int wins = 0;
  for (int r = -1; r < N; ++r) {
    double t[2] = {0, 0};
    for (int k = 0; k < 4; ++k) {
      int i = (k == 1 || k == 2) ^ (r & 1);
      uint64_t start = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);
      int rc = variants[i](zeros, loops / COPIES);
      uint64_t end = clock_gettime_nsec_np(CLOCK_MONOTONIC_RAW);
      assert(rc == 0);
      t[i] += (end - start) / (2.0 * loops * 135);
    }
    if (r < 0) continue;
    series[0][r] = t[0];
    series[1][r] = t[1];
    series[2][r] = 100 * (1 - t[1] / t[0]);
    wins += t[0] > t[1];
  }
  for (int j = 0; j < 3; ++j) qsort(series[j], N, sizeof(double), compare);
  printf("lengths 1..%d ns/CRC old %.4f new %.4f paired reduction %.2f%% "
         "q1 %.2f q3 %.2f wins %d/%d\n", width, series[0][N/2], series[1][N/2],
         series[2][N/2], series[2][N/4], series[2][N*3/4], wins, N);
}

int main(void) {
  check();
  bench(9, old_b9, new_b9);
  bench(15, old_b15, new_b15);
}
