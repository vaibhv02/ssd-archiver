/*
 * Launcher for "SSD Archiver.app".
 *
 * macOS privacy permissions (Full Disk Access, Removable Volumes) are granted
 * to an app, and child processes inherit the app's grant. This launcher runs
 * the archiver as a child process, so only this app needs Full Disk Access,
 * not the system-wide Python interpreter.
 *
 * PYTHON_PATH is supplied at build time by ssd_archiver.macos_app.build_app().
 */
#include <spawn.h>
#include <stdio.h>
#include <sys/wait.h>

#ifndef PYTHON_PATH
#error "PYTHON_PATH must be defined at compile time"
#endif

extern char **environ;

int main(void) {
    char *argv[] = {PYTHON_PATH, "-m", "ssd_archiver.cli_auto", NULL};
    pid_t pid;
    int rc = posix_spawn(&pid, PYTHON_PATH, NULL, NULL, argv, environ);
    if (rc != 0) {
        fprintf(stderr, "SSD Archiver: could not start %s (error %d)\n", PYTHON_PATH, rc);
        return 1;
    }
    int status = 0;
    if (waitpid(pid, &status, 0) < 0) {
        return 1;
    }
    return WIFEXITED(status) ? WEXITSTATUS(status) : 1;
}
