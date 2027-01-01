// Only the isolated Blood pool-drain test uses this forced include.
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>

static int count_tls_close(int fd) {
    static int calls;
    // This test leaves exactly one native socket in the pool.
    if (++calls != 1) {
        fputs("TLS pool drain attempted a second native close\n", stderr);
        _Exit(1);
    }
    int status = close(fd);
    if (status == 0) {
        FILE *marker = fopen(CODEX_TLS_CLOSE_MARKER, "wx");
        if (!marker || fputs("closed\n", marker) == EOF || fclose(marker)) {
            fputs("TLS pool drain could not write the native close marker\n", stderr);
            _Exit(1);
        }
    }
    return status;
}
#define close(fd) count_tls_close(fd)
