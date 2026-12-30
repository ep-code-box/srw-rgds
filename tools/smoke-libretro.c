#include <dlfcn.h>
#include <stdio.h>
#include <string.h>
#include "libretro.h"

int main(int argc, char **argv)
{
    if (argc != 2) {
        fprintf(stderr, "usage: %s /path/to/armsx2_libretro.so\n", argv[0]);
        return 2;
    }
    void *core = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!core) {
        fprintf(stderr, "dlopen: %s\n", dlerror());
        return 1;
    }
    const char *required[] = {
        "retro_init", "retro_deinit", "retro_api_version",
        "retro_get_system_info", "retro_get_system_av_info",
        "retro_set_environment", "retro_set_video_refresh",
        "retro_set_audio_sample", "retro_set_audio_sample_batch",
        "retro_set_input_poll", "retro_set_input_state",
        "retro_set_controller_port_device", "retro_reset", "retro_run",
        "retro_serialize_size", "retro_serialize", "retro_unserialize",
        "retro_cheat_reset", "retro_cheat_set", "retro_load_game",
        "retro_load_game_special", "retro_unload_game", "retro_get_region",
        "retro_get_memory_data", "retro_get_memory_size"
    };
    for (size_t i = 0; i < sizeof(required) / sizeof(required[0]); ++i) {
        if (!dlsym(core, required[i])) {
            fprintf(stderr, "missing symbol: %s\n", required[i]);
            dlclose(core);
            return 1;
        }
    }
    unsigned (*api_version)(void) = (unsigned (*)(void))dlsym(core, "retro_api_version");
    void (*get_info)(struct retro_system_info *) =
        (void (*)(struct retro_system_info *))dlsym(core, "retro_get_system_info");
    struct retro_system_info info = {0};
    get_info(&info);
    if (api_version() != RETRO_API_VERSION || !info.library_name ||
        strcmp(info.library_name, "ARMSX2") || !info.valid_extensions ||
        !info.need_fullpath) {
        fprintf(stderr, "unexpected libretro metadata\n");
        dlclose(core);
        return 1;
    }
    printf("PASS: dlopen(RTLD_NOW), 25 libretro exports, API %u, %s %s\n",
        api_version(), info.library_name, info.library_version ? info.library_version : "");
    dlclose(core);
    return 0;
}
