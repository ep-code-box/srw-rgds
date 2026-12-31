// Stands in for Vita3K's header of this name, which needs spdlog and Boost: messages go to standard error.
#pragma once
#include <util/fs.h>
#include <fmt/format.h>
#include <fmt/ostream.h>
#define UNPACK_SAY(level, ...) fmt::print(stderr, "{}: {}\n", level, fmt::format(__VA_ARGS__))
#define LOG_TRACE(...) ((void)0)
#define LOG_DEBUG(...) ((void)0)
#define LOG_INFO(...) ((void)0)
#define LOG_WARN(...) UNPACK_SAY("warning", __VA_ARGS__)
#define LOG_ERROR(...) UNPACK_SAY("error", __VA_ARGS__)
#define LOG_CRITICAL(...) UNPACK_SAY("error", __VA_ARGS__)
