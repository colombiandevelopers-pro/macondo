/* Macondo Game Engine (copyright) Colombian Developers(c) 2026 GPL V2 */

#pragma once
#include <stddef.h>
#include <stdint.h>
int open(const char* path, int mode);
int close(int fd);
int lseek(int fd, uint32_t offset, int mode);
int read(int fd, void* buffer, size_t length);
int write(int fd, const void* buffer, size_t length);
