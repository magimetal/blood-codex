// Only the isolated single-socket Blood close probes use this forced include.
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static int count_tls_close(int fd) {
    static int calls;
    if (++calls != 1) {
        fputs("TLS adapter attempted a second native close\n", stderr);
        _Exit(1);
    }
    int status = close(fd);
    if (status == 0) {
        FILE *marker = fopen(CODEX_TLS_CLOSE_MARKER, "wx");
        if (!marker || fputs("closed\n", marker) == EOF || fclose(marker)) {
            fputs("TLS adapter could not write the native close marker\n", stderr);
            _Exit(1);
        }
    }
    return status;
}
#define close(fd) count_tls_close(fd)
