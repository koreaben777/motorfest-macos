// FX가 쓰는 SPIRV-Cross 설정으로 자체 검사 모듈을 변환하고 이 맥의 Metal 컴파일러로 확인한다.
#import <Metal/Metal.h>
#include <fstream>
#include <iostream>
#include "spirv_msl.hpp"

int main(int argc, char **argv) {
    @autoreleasepool {
        if (argc != 2) return 2;
        std::ifstream src(argv[1], std::ios::binary | std::ios::ate);
        const auto size = src.tellg();
        if (size < 20 || size > 65536 || size % 4) return 2;
        std::vector<uint32_t> words(size / 4);
        if (!src.seekg(0).read(reinterpret_cast<char *>(words.data()), size)) return 2;
        using namespace SPIRV_CROSS_NAMESPACE;
        CompilerMSL shader(std::move(words));
        auto options = shader.get_msl_options();
        options.set_msl_version(3, 0);
        options.argument_buffers = true;
        options.argument_buffers_tier = CompilerMSL::Options::ArgumentBuffersTier::Tier2;
        shader.set_msl_options(options);
        auto resources = shader.get_shader_resources();
        auto map_set = [&](const auto &resource) {
            // ID 0은 각 세트의 버퍼 크기 정보에 사용된다.
            MSLResourceBinding b{};
            b.stage = shader.get_execution_model();
            b.desc_set = shader.get_decoration(resource.id, spv::DecorationDescriptorSet);
            b.binding = shader.get_decoration(resource.id, spv::DecorationBinding);
            b.msl_buffer = 1;
            b.msl_texture = 2;
            b.count = 1;
            shader.add_msl_resource_binding(b);
        };
        for (auto &r : resources.storage_buffers) map_set(r);
        for (auto &r : resources.storage_images) map_set(r);
        auto msl = shader.compile();
        std::cout << msl << std::flush;
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        if (!device) return 2;
        NSError *error = nil;
        id<MTLLibrary> lib = [device newLibraryWithSource:[NSString stringWithUTF8String:msl.c_str()]
                                                 options:nil error:&error];
        if (!lib) {
            std::cerr << error.localizedDescription.UTF8String << std::endl;
            return 1;
        }
        return 0;
    }
}
