/*
 * SPDX-License-Identifier: MIT
 * Xnuva Migration Module: private, offline Berkeley DB record bridge.
 *
 * Build this same source twice as a reader (BDB 6.2 or 5.3) and once
 * as a writer (BDB 5.3 only). The source wallet must be a verified,
 * closed disposable backup. The destination must not exist.
 *
 * Records are transferred only through a local anonymous pipe; no
 * key/record dump is created. Never send the stream over SSH, log it,
 * or redirect it to a file. The address, key and transaction records
 * are opaque byte sequences and are never interpreted or rewritten.
 *
 * This is a candidate compatibility utility, not a release-qualified
 * wallet converter. Independently verify the input and output database,
 * compare SHA-256 of the complete ordered record streams, then use the
 * existing native descriptor migration and same-tip reconciliation.
 * Do not distribute locally linked Berkeley DB 6.2 binaries.
 */
#include <db.h>
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>

#if !defined(READER) && (DB_VERSION_MAJOR != 5 || DB_VERSION_MINOR != 3)
#error The compatibility writer must use Berkeley DB 5.3.
#endif
#define MAX_RECORD (64U * 1024U * 1024U)
static const unsigned char signature[] = "XNUVA-BDB-RECORDS-1\n";

static void fail(const char *msg) {
    fprintf(stderr, "%s\n", msg);
    exit(EXIT_FAILURE);
}
static void check(int rc, const char *where) {
    if (rc) {
        fprintf(stderr, "%s: %s\n", where, db_strerror(rc));
        exit(EXIT_FAILURE);
    }
}
static void require_pipe(int fd) {
    struct stat st;
    if (fstat(fd, &st) != 0 || !S_ISFIFO(st.st_mode))
        fail("Refusing record transfer except through an anonymous/local pipe");
}
static void regular_file(const char *path) {
    struct stat st;
    if (lstat(path, &st) || !S_ISREG(st.st_mode))
        fail("Source must be a regular, non-symlink file");
}
static DB *fresh_handle(void) {
    DB *db = NULL;
    check(db_create(&db, NULL, 0), "db_create");
    return db;
}
static void write_bytes(const void *p, size_t n) {
    if (n && fwrite(p, 1, n, stdout) != n) fail("Record pipe write failed");
}
static void read_bytes(void *p, size_t n) {
    if (n && fread(p, 1, n, stdin) != n) fail("Truncated record stream");
}
#ifdef READER
static void write_u32(uint32_t n) {
    unsigned char b[4] = {n >> 24, n >> 16, n >> 8, n};
    write_bytes(b, sizeof(b));
}
static void read_records(const char *path) {
    require_pipe(STDOUT_FILENO);
    regular_file(path);
    DB *db = fresh_handle();
    check(db->open(db, NULL, path, "main", DB_BTREE, DB_RDONLY, 0),
          "open source main subdatabase");
    DBC *cursor = NULL;
    check(db->cursor(db, NULL, &cursor, 0), "cursor");
    DBT key = {0}, value = {0};
    int rc;
    unsigned long long count = 0;
    write_bytes(signature, sizeof(signature) - 1);
    while ((rc = cursor->get(cursor, &key, &value, DB_NEXT)) == 0) {
        if (!key.size || key.size > MAX_RECORD || value.size > MAX_RECORD)
            fail("Unsupported record size");
        write_u32(key.size);
        write_u32(value.size);
        write_bytes(key.data, key.size);
        write_bytes(value.data, value.size);
        ++count;
    }
    if (rc != DB_NOTFOUND) check(rc, "read record");
    check(cursor->close(cursor), "close cursor");
    check(db->close(db, 0), "close source");
    if (!count) fail("Empty wallet database");
    write_u32(0);
    write_u32(0);
    if (fflush(stdout) || ferror(stdout)) fail("Record pipe flush failed");
    fprintf(stderr, "Verified stream record count: %llu\n", count);
}
#else
static uint32_t read_u32(void) {
    unsigned char b[4];
    read_bytes(b, sizeof(b));
    return ((uint32_t)b[0] << 24) | ((uint32_t)b[1] << 16) |
           ((uint32_t)b[2] << 8) | (uint32_t)b[3];
}
static void reset_lsn(const char *path) {
    char *dir = strdup(path);
    if (!dir) fail("Allocation failed");
    char *base = strrchr(dir, '/');
    if (!base || base == dir || !base[1])
        fail("Destination requires an absolute private workspace path");
    *base++ = '\0';
    DB_ENV *env = NULL;
    check(db_env_create(&env, 0), "db_env_create");
    check(env->open(env, dir, DB_CREATE | DB_INIT_MPOOL | DB_PRIVATE, 0600),
          "open private environment");
    check(env->lsn_reset(env, base, 0), "reset standalone database LSNs");
    check(env->close(env, 0), "close private environment");
    free(dir);
}
static void write_records(const char *path) {
    require_pipe(STDIN_FILENO);
    if (path[0] != '/') fail("Destination must be an absolute path");
    struct stat st;
    if (lstat(path, &st) == 0 || errno != ENOENT)
        fail("Destination exists or is inaccessible");
    unsigned char header[sizeof(signature) - 1];
    read_bytes(header, sizeof(header));
    if (memcmp(header, signature, sizeof(header))) fail("Invalid record stream");
    DB *db = fresh_handle();
    check(db->set_pagesize(db, 4096), "set page size");
    check(db->open(db, NULL, path, "main", DB_BTREE,
                   DB_CREATE | DB_EXCL, 0600), "create destination");
    unsigned long long count = 0;
    for (;;) {
        uint32_t kn = read_u32(), vn = read_u32();
        if (!kn && !vn) break;
        if (!kn || kn > MAX_RECORD || vn > MAX_RECORD) fail("Unsupported record size");
        void *k = malloc(kn), *v = malloc(vn ? vn : 1);
        if (!k || !v) fail("Allocation failed");
        read_bytes(k, kn);
        read_bytes(v, vn);
        DBT key = {0}, value = {0};
        key.data = k; key.size = kn;
        value.data = v; value.size = vn;
        check(db->put(db, NULL, &key, &value, DB_NOOVERWRITE), "write record");
        free(k); free(v);
        ++count;
    }
    if (getchar() != EOF || ferror(stdin) || !count) fail("Invalid record stream end");
    check(db->sync(db, 0), "sync destination");
    check(db->close(db, 0), "close destination");
    reset_lsn(path);
    fprintf(stderr, "Written record count: %llu\n", count);
}
#endif
int main(int argc, char **argv) {
    umask(077);
    if (argc == 2 && !strcmp(argv[1], "--version")) {
        puts(db_version(NULL, NULL, NULL));
        return EXIT_SUCCESS;
    }
    if (argc != 3) fail("Usage: bridge --version | verify FILE | records FILE");
    if (!strcmp(argv[1], "verify")) {
        regular_file(argv[2]);
        DB *db = fresh_handle();
        check(db->verify(db, argv[2], NULL, NULL, 0), "verify database");
        fprintf(stderr, "Database verification PASS\n");
    } else if (!strcmp(argv[1], "records")) {
#ifdef READER
        read_records(argv[2]);
#else
        write_records(argv[2]);
#endif
    } else fail("Unknown operation");
    return EXIT_SUCCESS;
}
