// Local Linux/ARM64 measurement build only. Never emit guest pointers or payloads.
#pragma once
#include <atomic>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <unistd.h>

namespace mf26 {
using U = uint64_t;
using Counter = std::atomic<U>;
enum { compiled, repeat, prior, alloc, full, reset, flush, game, anon, sendok, recvok,
       sendbytes, recvbytes, ioctlok, ioctlus, waits, waitus, timedout, vectorwait, fields };
inline Counter totals[fields]{}, seen[1 << 21]{}, target{}, checks{}, next{}, waiting{}, peer{};
inline U us(clockid_t id) {
  timespec t{};
  clock_gettime(id, &t);
  return U(t.tv_sec)*1000000 + t.tv_nsec/1000;
}
inline void record(const char* data, int len) {
  char path[96];
  snprintf(path, sizeof path, "/home/steamos/mf26/out/%d", getpid());
  int fd = open(path, O_WRONLY|O_NOFOLLOW|O_APPEND|O_CREAT|O_CLOEXEC, 0600);
  if (fd >= 0) {
    (void)!write(fd, data, len);
    close(fd);
  }
}
inline void block(U ip, const char* file) {
  if (!target) {
    if (checks++ % 1024) return;
    char name[32]{};
    int fd = open("/proc/self/comm", O_RDONLY|O_CLOEXEC);
    if (fd < 0) return;
    auto n = read(fd, name, sizeof name - 1);
    close(fd);
    if (n < 13 || strncasecmp(name, "thecrewmotorf", 13)) return;
    target = getpid();
  }
  ++totals[compiled];
  if (!file) ++totals[anon];
  else if (strcasestr(file, "thecrewmotorfest.exe")) ++totals[game];
  // Exact low-half entry comparison. Slot replacement loses some repeats.
  constexpr U mask = (1ULL<<48)-1;
  if (ip && ip <= mask) {
    U tag = ip | (totals[alloc].load() << 48);
    U old = seen[(ip * 11400714819323198485ULL) >> 43].exchange(tag);
    if ((old & mask) == ip) {
      ++totals[repeat];
      if (old != tag) ++totals[prior];
    }
  }
  U now = us(CLOCK_REALTIME)/1000000;
  U last = next.load();
  if (now > last && next.compare_exchange_strong(last, now)) {
    char line[640];
    int n = snprintf(line, sizeof line, "C %lu", now);
    for (auto& v : totals) n += snprintf(line+n, sizeof line-n, " %lu", v.load());
    line[n++] = '\n';
    record(line, n);
  }
}
struct Wait {
  U key, start;
  explicit Wait(U addr) : key(addr), start(us(CLOCK_MONOTONIC)) {
    peer = 0;
    waiting = key;
  }
  U done(U ret) {
    U dt = us(CLOCK_MONOTONIC)-start;
    waiting = 0;
    ++totals[waits];
    totals[waitus] += dt;
    if (int64_t(ret) == -110) ++totals[timedout];
    if (!key) ++totals[vectorwait];
    if (dt >= 2000) {
      static U ids[1024]{};
      unsigned i = 0;
      if (key) {
        for (i=1; i<1024 && ids[i] && ids[i]!=key; ++i) {}
        if (i<1024) ids[i]=key;
      }
      char line[160];
      int n = snprintf(line, sizeof line, "W %lu %lu %u %ld %lu\n", us(CLOCK_REALTIME), dt, i, int64_t(ret), peer.load());
      record(line, n);
    }
    return ret;
  }
};
}
