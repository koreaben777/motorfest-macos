// Used only by the P23 build of the Venus layer, under the P22 file lock.
struct ThreadTag {
    int fd = open("/proc/thread-self/schedstat", O_RDONLY | O_CLOEXEC);
    ~ThreadTag() { if (fd >= 0) close(fd); }
};

inline uint16_t threadTag() {
    thread_local ThreadTag tag;
    return tag.fd > 0 && tag.fd < 65536 ? tag.fd : 0;
}

struct Link {
    uint64_t at, first, ready;
    uint16_t owner, recorder, queue, buffers;
};
static_assert(sizeof(Link) == 32);

struct Links {
    FILE *file = output("p23");
    uint32_t count = 0;
    std::unordered_map<VkQueue, uint16_t> queues;
    std::unordered_map<VkCommandBuffer, Link> pending;

    ~Links() { if (file) fclose(file); }

    template<class C, class... Args>
    void record(uint64_t start, uint64_t elapsed, char kind, C handle, Args... args) {
        if (!file || count >= 4194304 || ferror(file)) return;
        uint16_t id = threadTag();
        Link row{start, 0, 0, id, 0, 0, 0};
        if constexpr (std::is_same_v<C, VkCommandBuffer>) {
            if (kind == 'B') {
                if (pending.size() >= 65536) pending.clear();
                pending[handle] = row;
                // Also keep the first begin after a quiet period, even for secondary buffers.
                thread_local uint64_t last;
                uint64_t prev = last;
                last = start;
                if (start - prev < 250000) return;
            } else {
                auto it = pending.find(handle);
                if (it != pending.end()) it->second.ready = start + elapsed;
                return;
            }
        } else if constexpr (std::is_same_v<C, VkQueue>) {
            row.queue = queues.emplace(handle, queues.size()+1).first->second;
            match(row, args...);
        } else {
            row.first = start + elapsed;
            row.buffers = kind; // device wait or acquire, not a queue submission
        }
        fwrite_unlocked(&row, sizeof row, 1, file);
        ++count;
    }

    template<class Info>
    void match(Link& row, uint32_t n, const Info *info, VkFence) {
        bool complete = true;
        for (uint32_t i = 0; i < n; ++i) {
            const auto& s = info[i];
            auto add = [&](VkCommandBuffer c) {
                auto it = pending.find(c);
                if (it == pending.end() || !it->second.ready || row.buffers == UINT16_MAX) {
                    complete = false;
                    return;
                }
                const auto& b = it->second;
                if (!row.first || b.at < row.first) {
                    row.first = b.at;
                    row.recorder = b.owner;
                }
                row.ready = std::max(row.ready, b.ready);
                ++row.buffers;
            };
            if constexpr (std::is_same_v<Info, VkSubmitInfo>) {
                for (uint32_t j = 0; j < s.commandBufferCount; ++j) add(s.pCommandBuffers[j]);
            } else {
                for (uint32_t j = 0; j < s.commandBufferInfoCount; ++j) add(s.pCommandBufferInfos[j].commandBuffer);
            }
        }
        if (!complete) row = {row.at, 0, 0, row.owner, 0, row.queue, 0};
    }
};
