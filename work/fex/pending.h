// Aggregate blocking syscall classes in the second local diagnostic build.
#pragma once
#include <atomic>
#include <cerrno>
#include <cstdio>
#include <cstdint>
#include <ctime>
#include <sys/stat.h>
#include <sys/socket.h>
#include <unistd.h>

namespace pending {
using U = uint64_t;
struct Entry {
  std::atomic<U> tag{};
  std::atomic<int> fd{-1};
  std::atomic<char> wait{};
};
inline Entry entries[4096];
inline U now() {
  timespec t{};
  clock_gettime(CLOCK_MONOTONIC, &t);
  return U(t.tv_sec)*1000 + t.tv_nsec/1000000;
}
struct Scope {
  Entry* slot{};
  U tag{};
  Scope(bool enabled, U nr, U fd, U request=0) {
    if (!enabled) return;
    switch (nr) {
      case 0: case 7: case 16: case 19: case 23: case 34: case 35: case 42:
      case 44: case 45: case 46: case 47: case 61: case 130: case 202: case 230: case 232: case 307:
      case 270: case 271: case 281: case 299: case 441: case 449: case 455: break;
      default: return;
    }
    U tid = gettid();
    slot = &entries[tid%4096];
    tag = (tid<<42) | (nr<<32) | uint32_t(now());
    slot->fd = nr==0 || nr==16 || nr==19 || nr==42 || (nr>=44 && nr<=47) || nr==299 || nr==307 ? int(fd) : -1;
    // Linux ntsync.h, type 'N' and WAIT_ANY/WAIT_ALL. Store no other request data.
    slot->wait = nr!=16 ? 0 : (request&65535)==0x4e82 ? 'A' : (request&65535)==0x4e83 ? 'L' : 0;
    slot->tag = tag;
  }
  template<typename Emit>
  void finish(int64_t result, Emit emit) {
    if (!slot || slot->tag != tag) return;
    U nr = (tag>>32)&1023;
    auto ms = uint32_t(now()-uint32_t(tag));
    int saved = errno;
    char kind = 0;
    if (nr==16 && slot->wait && ms>=2000) kind = 'D';
    // Only socket-specific syscalls. No endpoints, handles or message data.
    if (nr==42 || (nr>=44 && nr<=47) || nr==299 || nr==307) {
      int family{};
      socklen_t n = sizeof family;
      if (getsockopt(slot->fd,SOL_SOCKET,SO_DOMAIN,&family,&n)) kind = 'X';
      else if (family==AF_INET || family==AF_INET6) kind = 'N';
    }
    if (kind) {
      timespec t{};
      clock_gettime(CLOCK_REALTIME,&t);
      char line[128];
      int n = snprintf(line,sizeof line,"%c %lu %lu %lu %u %ld\n",kind,
          U(t.tv_sec)*1000000 + t.tv_nsec/1000,tag>>42,nr,ms,result);
      emit(line,n);
    }
    errno = saved;
  }
  ~Scope() {
    if (slot) slot->tag.compare_exchange_strong(tag,0);
  }
};
template<typename Emit>
void sample(U ts, Emit emit) {
  for (auto& e: entries) {
    U v = e.tag;
    if (!v) continue;
    auto age = uint32_t(now()-uint32_t(v));
    if (age < 2000 || age > 4200000) continue;
    int fd = e.fd;
    struct stat s{};
    char type = 'X', wait = e.wait;
    if (fd>=0 && !fstat(fd,&s)) {
      type = S_ISFIFO(s.st_mode)?'P':S_ISSOCK(s.st_mode)?'S':S_ISCHR(s.st_mode)?'C':S_ISREG(s.st_mode)?'F':'O';
      struct stat nt{};
      if (type=='C' && wait && !stat("/dev/ntsync",&nt) && s.st_rdev==nt.st_rdev) type=wait;
    }
    if (e.tag == v) emit(ts,v>>42,(v>>32)&1023,age,type);
  }
}
}
