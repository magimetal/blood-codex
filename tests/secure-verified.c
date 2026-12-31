// Use the same wrapper and native adapter as an external consumer.
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

uint64_t codex_ssl_open(uint64_t, const char *, size_t, const char *, size_t);
int32_t codex_ssl_handshake(uint64_t, int32_t);
int32_t codex_ssl_read(uint64_t, uint8_t *, size_t, int32_t);
void codex_ssl_close(uint64_t);

int main(int argc, char **argv) {
    if (argc != 5) return 2;
    int fd = atoi(argv[1]);
    int expected = atoi(argv[4]);
    uint64_t tls = codex_ssl_open(fd, argv[2], strlen(argv[2]), argv[3], strlen(argv[3]));
    int32_t result = 0;
    if (tls) {
        for (int i = 0; i < 50; i++) {
            result = codex_ssl_handshake(tls, 50);
            if (result != -1) break;
        }
        if (result == 1 && expected == 1) {
            uint8_t byte = 0;
            for (int i = 0; i < 50; i++) {
                result = codex_ssl_read(tls, &byte, 1, 50);
                if (result != -1) break;
            }
            if (result == 1 && byte != 'X') result = -99;
        }
        codex_ssl_close(tls);
    } else {
        close(fd);
    }
    if (result != expected || (!expected && tls)) {
        fprintf(stderr, "TLS result %d, expected %d\n", result, expected);
        return 1;
    }
    return 0;
}
