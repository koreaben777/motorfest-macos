// sets.spvasm과 같은 세트 번호를 사용한다. sets.inc는 빌드 시 생성한 SPIR-V 단어다.
static int check_sets(PFN_vkGetInstanceProcAddr lookup, VkInstance instance, VkDevice device,
                      VkQueue queue, VkCommandPool pool, VkCommandBuffer cmd,
                      VkBuffer buffer, volatile uint32_t *mapped, VkPipelineCache cache, int dynamic,
                      int mixed) {
    static const uint32_t code[] = {
#include "sets.inc"
    };
    LOAD(vkCreateShaderModule);
    LOAD(vkCreateDescriptorSetLayout);
    LOAD(vkCreatePipelineLayout);
    LOAD(vkCreateComputePipelines);
    LOAD(vkCreateDescriptorPool);
    LOAD(vkAllocateDescriptorSets);
    LOAD(vkUpdateDescriptorSets);
    LOAD(vkBeginCommandBuffer);
    LOAD(vkCmdBindPipeline);
    LOAD(vkCmdBindDescriptorSets);
    LOAD(vkCmdDispatch);
    LOAD(vkCmdPipelineBarrier);
    LOAD(vkEndCommandBuffer);
    LOAD(vkQueueSubmit);
    LOAD(vkQueueWaitIdle);
    LOAD(vkResetCommandPool);
    LOAD(vkDestroyDescriptorPool);
    LOAD(vkDestroyPipeline);
    LOAD(vkDestroyPipelineLayout);
    LOAD(vkDestroyShaderModule);
    LOAD(vkDestroyDescriptorSetLayout);

    const VkDescriptorType type = dynamic ? VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    VkDescriptorSetLayoutBinding binding = {.descriptorType = type, .descriptorCount = 1,
        .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo layoutInfo = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    VkDescriptorSetLayout empty, active, layouts[20];
    CHECK(vkCreateDescriptorSetLayout(device, &layoutInfo, NULL, &empty));
    layoutInfo.bindingCount = 1;
    layoutInfo.pBindings = &binding;
    CHECK(vkCreateDescriptorSetLayout(device, &layoutInfo, NULL, &active));
    const uint32_t indices[] = {1, 8, 19};
    for (int i = 0; i < 20; ++i) layouts[i] = empty;
    for (int i = 0; i < 3; ++i) layouts[indices[i]] = active;
    if (mixed) {
        binding.descriptorType = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC;
        CHECK(vkCreateDescriptorSetLayout(device, &layoutInfo, NULL, &layouts[1]));
    }
    VkPipelineLayout layout;
    const VkPipelineLayoutCreateInfo plc = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = 20, .pSetLayouts = layouts};
    CHECK(vkCreatePipelineLayout(device, &plc, NULL, &layout));
    VkShaderModule module;
    const VkShaderModuleCreateInfo mc = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = sizeof(code), .pCode = code};
    CHECK(vkCreateShaderModule(device, &mc, NULL, &module));
    VkPipeline pipeline;
    const VkComputePipelineCreateInfo pc = {.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .layout = layout, .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
        .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = module, .pName = "main"}};
    CHECK(vkCreateComputePipelines(device, cache, 1, &pc, NULL, &pipeline));
    const VkDescriptorPoolSize capacity[] = {{type, 3}, {VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC, 1}};
    const VkDescriptorPoolCreateInfo dc = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 3, .poolSizeCount = mixed ? 2 : 1, .pPoolSizes = capacity};
    VkDescriptorPool descriptors;
    CHECK(vkCreateDescriptorPool(device, &dc, NULL, &descriptors));
    VkDescriptorSet sets[3];
    for (int i = 0; i < 3; ++i) {
        const VkDescriptorSetAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
            .descriptorPool = descriptors, .descriptorSetCount = 1, .pSetLayouts = &layouts[indices[i]]};
        CHECK(vkAllocateDescriptorSets(device, &ai, &sets[i]));
        const VkDescriptorBufferInfo range = {buffer, dynamic ? 0 : 256u * i, sizeof(uint32_t)};
        const VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
            .dstSet = sets[i], .descriptorCount = 1, .descriptorType = mixed && i == 0
                ? VK_DESCRIPTOR_TYPE_STORAGE_BUFFER_DYNAMIC : type, .pBufferInfo = &range};
        vkUpdateDescriptorSets(device, 1, &write, 0, NULL);
    }
    const VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    const VkMemoryBarrier barrier = {.sType = VK_STRUCTURE_TYPE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_SHADER_WRITE_BIT, .dstAccessMask = VK_ACCESS_HOST_READ_BIT};
    const VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1,
        .pCommandBuffers = &cmd};
    for (uint32_t n = 0; n < 64; ++n) {
        const uint32_t shift = dynamic && (n & 1) ? 512 : 0;
        const uint32_t offsets[] = {0, 256 + shift, 512 + shift};
        mapped[0] = 0;
        mapped[offsets[1] / 4] = n + 1;
        mapped[offsets[2] / 4] = 1000 + 2 * n;
        CHECK(vkBeginCommandBuffer(cmd, &begin));
        vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
        if (mixed) {
            // 한 명령 버퍼에서 입력을 A → B → A로 바꾸고 출력 위치도 매번 이동한다.
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 19, 1, &sets[2], 0, NULL);
            for (uint32_t i = 0; i < 3; ++i) {
                const uint32_t dst = i == 0 ? 0 : 512 + i * 256;
                mapped[dst / 4] = 0;
                vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 1, 1, sets, 1, &dst);
                vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 8, 1,
                                        &sets[i == 1 ? 2 : 1], 0, NULL);
                // P8에서 같은 파이프라인을 다시 바인딩해도 새 세트와 오프셋이 적용돼야 한다.
                if (i) vkCmdBindPipeline(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, pipeline);
                vkCmdDispatch(cmd, 1, 1, 1);
            }
        } else if (cache && (n & 2)) {
            // Venus가 보내는 빈 슬롯은 기존 세트와 동적 오프셋을 유지해야 한다.
            VkDescriptorSet sparse[20] = {0};
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 19, 1, &sets[2],
                                    dynamic, dynamic ? &offsets[2] : NULL);
            sparse[1] = sets[0];
            sparse[8] = sets[1];
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, 20, sparse,
                                    dynamic ? 2 : 0, dynamic ? offsets : NULL);
            vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 8, 1, sparse, 0, NULL);
        } else {
            for (int i = 0; i < 3; ++i)
                vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, indices[i], 1, &sets[i],
                                        dynamic, dynamic ? &offsets[i] : NULL);
        }
        if (!mixed) vkCmdDispatch(cmd, 1, 1, 1);
        // 같은 단계의 배리어가 연속돼도 개별 리소스 동기화는 유지한다.
        const VkMemoryBarrier barriers[] = {barrier, barrier};
        vkCmdPipelineBarrier(cmd, VK_PIPELINE_STAGE_COMPUTE_SHADER_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                             0, mixed ? 2 : 1, barriers, 0, NULL, 0, NULL);
        CHECK(vkEndCommandBuffer(cmd));
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        REQUIRE(mapped[0] == 1001 + 3 * n);
        if (mixed) REQUIRE(mapped[192] == 2000 + 4 * n && mapped[256] == mapped[0]);
        CHECK(vkResetCommandPool(device, pool, n % 2 ? VK_COMMAND_POOL_RESET_RELEASE_RESOURCES_BIT : 0));
    }
    vkDestroyDescriptorPool(device, descriptors, NULL);
    vkDestroyPipeline(device, pipeline, NULL);
    vkDestroyPipelineLayout(device, layout, NULL);
    vkDestroyShaderModule(device, module, NULL);
    if (mixed) vkDestroyDescriptorSetLayout(device, layouts[1], NULL);
    vkDestroyDescriptorSetLayout(device, active, NULL);
    vkDestroyDescriptorSetLayout(device, empty, NULL);
    return 0;
}

// 게스트가 maxBoundDescriptorSets를 넘는 레이아웃을 보내는 경우(모터페스트)를 재현한다. 세트 8과 19를
// limit과 limit + 8로 바꾼다. 드라이버는 메모리를 덮어쓰지 않고 파이프라인을 거부해야 하며, 넘친 세트의
// 바인딩은 무시해야 한다. 수정 전 드라이버는 파이프라인 생성에서 스택 배열을 넘어 쓰고(배포판도 stack
// protector로 중단된다), 바인딩에서 인코더의 _descriptorSets 뒤를 덮는다. limit + 8은 그 뒤 _pushDescData의
// 힙 포인터 자리라서, 덮이면 인코더를 해제할 때 할당되지 않은 포인터를 free한다(게임의 충돌과 같은 모양).
static int check_excess_sets(PFN_vkGetInstanceProcAddr lookup, VkInstance instance, VkDevice device,
                             VkQueue queue, VkCommandPool pool, VkCommandBuffer cmd, VkBuffer buffer,
                             uint32_t limit) {
    static const uint32_t words[] = {
#include "sets.inc"
    };
    LOAD(vkCreateShaderModule);
    LOAD(vkCreateDescriptorSetLayout);
    LOAD(vkCreatePipelineLayout);
    LOAD(vkCreateComputePipelines);
    LOAD(vkCreateDescriptorPool);
    LOAD(vkAllocateDescriptorSets);
    LOAD(vkUpdateDescriptorSets);
    LOAD(vkBeginCommandBuffer);
    LOAD(vkCmdBindDescriptorSets);
    LOAD(vkEndCommandBuffer);
    LOAD(vkQueueSubmit);
    LOAD(vkQueueWaitIdle);
    LOAD(vkResetCommandPool);
    LOAD(vkDestroyDescriptorPool);
    LOAD(vkDestroyPipelineLayout);
    LOAD(vkDestroyShaderModule);
    LOAD(vkDestroyDescriptorSetLayout);

    enum { kMaxSets = 64 };
    const uint32_t count = limit + 12, indices[] = {1, limit, limit + 8};
    REQUIRE(count <= kMaxSets);
    uint32_t code[sizeof(words) / sizeof(words[0])];
    memcpy(code, words, sizeof(words));
    int patched = 0;
    for (size_t i = 5; i < sizeof(code) / sizeof(code[0]); i += code[i] >> 16) {
        REQUIRE(code[i] >> 16);
        // OpDecorate <id> DescriptorSet <literal>
        if (code[i] == (4u << 16 | 71u) && code[i + 2] == 34u && (code[i + 3] == 8u || code[i + 3] == 19u)) {
            code[i + 3] = code[i + 3] == 8u ? indices[1] : indices[2];
            ++patched;
        }
    }
    REQUIRE(patched == 2);

    const VkDescriptorType type = VK_DESCRIPTOR_TYPE_STORAGE_BUFFER;
    const VkDescriptorSetLayoutBinding binding = {.descriptorType = type, .descriptorCount = 1,
        .stageFlags = VK_SHADER_STAGE_COMPUTE_BIT};
    VkDescriptorSetLayoutCreateInfo layoutInfo = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_LAYOUT_CREATE_INFO};
    VkDescriptorSetLayout empty, active, layouts[kMaxSets];
    CHECK(vkCreateDescriptorSetLayout(device, &layoutInfo, NULL, &empty));
    layoutInfo.bindingCount = 1;
    layoutInfo.pBindings = &binding;
    CHECK(vkCreateDescriptorSetLayout(device, &layoutInfo, NULL, &active));
    for (uint32_t i = 0; i < count; ++i) layouts[i] = empty;
    for (int i = 0; i < 3; ++i) layouts[indices[i]] = active;
    VkPipelineLayout layout;
    const VkPipelineLayoutCreateInfo plc = {.sType = VK_STRUCTURE_TYPE_PIPELINE_LAYOUT_CREATE_INFO,
        .setLayoutCount = count, .pSetLayouts = layouts};
    CHECK(vkCreatePipelineLayout(device, &plc, NULL, &layout));
    VkShaderModule module;
    const VkShaderModuleCreateInfo mc = {.sType = VK_STRUCTURE_TYPE_SHADER_MODULE_CREATE_INFO,
        .codeSize = sizeof(code), .pCode = code};
    CHECK(vkCreateShaderModule(device, &mc, NULL, &module));
    VkPipeline pipeline = VK_NULL_HANDLE;
    const VkComputePipelineCreateInfo pc = {.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO,
        .layout = layout, .stage = {.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO,
        .stage = VK_SHADER_STAGE_COMPUTE_BIT, .module = module, .pName = "main"}};
    REQUIRE(vkCreateComputePipelines(device, VK_NULL_HANDLE, 1, &pc, NULL, &pipeline) == VK_ERROR_INITIALIZATION_FAILED);
    REQUIRE(pipeline == VK_NULL_HANDLE);

    const VkDescriptorPoolSize capacity = {type, 3};
    const VkDescriptorPoolCreateInfo dc = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,
        .maxSets = 3, .poolSizeCount = 1, .pPoolSizes = &capacity};
    VkDescriptorPool descriptors;
    CHECK(vkCreateDescriptorPool(device, &dc, NULL, &descriptors));
    VkDescriptorSet sets[kMaxSets] = {0};
    for (int i = 0; i < 3; ++i) {
        const VkDescriptorSetAllocateInfo ai = {.sType = VK_STRUCTURE_TYPE_DESCRIPTOR_SET_ALLOCATE_INFO,
            .descriptorPool = descriptors, .descriptorSetCount = 1, .pSetLayouts = &active};
        CHECK(vkAllocateDescriptorSets(device, &ai, &sets[indices[i]]));
        const VkDescriptorBufferInfo range = {buffer, 256u * i, sizeof(uint32_t)};
        const VkWriteDescriptorSet write = {.sType = VK_STRUCTURE_TYPE_WRITE_DESCRIPTOR_SET,
            .dstSet = sets[indices[i]], .descriptorCount = 1, .descriptorType = type, .pBufferInfo = &range};
        vkUpdateDescriptorSets(device, 1, &write, 0, NULL);
    }
    // 빈 원소는 Venus가 그대로 전달하는 VK_NULL_HANDLE이다.
    const VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    const VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1,
        .pCommandBuffers = &cmd};
    for (int n = 0; n < 4; ++n) {
        CHECK(vkBeginCommandBuffer(cmd, &begin));
        vkCmdBindDescriptorSets(cmd, VK_PIPELINE_BIND_POINT_COMPUTE, layout, 0, count, sets, 0, NULL);
        CHECK(vkEndCommandBuffer(cmd));
        CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
        CHECK(vkResetCommandPool(device, pool, n % 2 ? VK_COMMAND_POOL_RESET_RELEASE_RESOURCES_BIT : 0));
    }
    vkDestroyDescriptorPool(device, descriptors, NULL);
    vkDestroyPipelineLayout(device, layout, NULL);
    vkDestroyShaderModule(device, module, NULL);
    vkDestroyDescriptorSetLayout(device, active, NULL);
    vkDestroyDescriptorSetLayout(device, empty, NULL);
    return 0;
}

// 게임이 대기·신호 세마포어보다 많은 타임라인 값을 넘기는 제출(모터페스트)을 재현한다. 이진 세마포어뿐이면 값은
// 무시되므로 개수가 달라도 된다. MoltenVK는 API 버전과 무관하게 이 구조체를 읽는다. 수정 전 드라이버는 값의
// 개수만큼 세마포어 배열을 넘어 쓴다. ASan 빌드에서는 첫 제출에서 드러난다.
static int check_semaphore_values(PFN_vkGetInstanceProcAddr lookup, VkInstance instance, VkDevice device,
                                  VkQueue queue) {
    LOAD(vkCreateSemaphore);
    LOAD(vkQueueSubmit);
    LOAD(vkQueueWaitIdle);
    LOAD(vkDestroySemaphore);
    const VkSemaphoreCreateInfo sc = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkSemaphore first, second;
    CHECK(vkCreateSemaphore(device, &sc, NULL, &first));
    CHECK(vkCreateSemaphore(device, &sc, NULL, &second));
    enum { kValues = 64 };
    static const uint64_t values[kValues] = {0};
    const VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    const VkTimelineSemaphoreSubmitInfo timeline = {.sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .waitSemaphoreValueCount = kValues, .pWaitSemaphoreValues = values,
        .signalSemaphoreValueCount = kValues, .pSignalSemaphoreValues = values};
    const VkSubmitInfo submits[] = {
        {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .signalSemaphoreCount = 1, .pSignalSemaphores = &first},
        {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = &timeline, .waitSemaphoreCount = 1,
         .pWaitSemaphores = &first, .pWaitDstStageMask = &stage, .signalSemaphoreCount = 1,
         .pSignalSemaphores = &second},
        {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1, .pWaitSemaphores = &second,
         .pWaitDstStageMask = &stage},
    };
    for (int n = 0; n < 16; ++n) {
        CHECK(vkQueueSubmit(queue, 3, submits, VK_NULL_HANDLE));
        CHECK(vkQueueWaitIdle(queue));
    }
    // 한 번에 제출한 두 신호를 다음 작업이 모두 소비해야 한다.
    const VkSemaphore pair[] = {first, second};
    const VkPipelineStageFlags stages[] = {stage, stage};
    const VkSubmitInfo both[] = {
        {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .signalSemaphoreCount = 2, .pSignalSemaphores = pair},
        {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 2, .pWaitSemaphores = pair,
         .pWaitDstStageMask = stages},
    };
    CHECK(vkQueueSubmit(queue, 2, both, VK_NULL_HANDLE));
    CHECK(vkQueueWaitIdle(queue));
    vkDestroySemaphore(device, second, NULL);
    vkDestroySemaphore(device, first, NULL);
    return 0;
}
