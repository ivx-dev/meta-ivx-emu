/* The tests' stand-in for a systemd socket unit and its service, as far as p11-kit server sees them.
 *
 *     socket-unit PATH MODE SOCKETUSER SOCKETGROUP USER GROUP PROGRAM ARGS...
 *
 * As root: makes the folder of PATH (0755) and a listening Unix socket at PATH, owned SOCKETUSER:SOCKETGROUP with MODE
 * (octal), as ListenStream=, SocketUser=, SocketGroup= and SocketMode= make it. Then it becomes USER:GROUP (User=,
 * Group=, no other groups) and runs PROGRAM with the socket as descriptor 3 and LISTEN_PID/LISTEN_FDS, as systemd
 * starts a service from its socket.
 */
#include <grp.h>
#include <pwd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <unistd.h>

int main(int argc, char **argv)
{
    if (argc < 8) {
        fprintf(stderr, "usage: socket-unit PATH MODE SOCKETUSER SOCKETGROUP USER GROUP PROGRAM ARGS...\n");
        return 2;
    }
    /* getpwnam and getgrnam answer in one static place each: every answer is taken before the next question */
    struct passwd *pw;
    struct group *gr;
    uid_t su, u;
    gid_t sg, gid;
    if (!(pw = getpwnam(argv[3])) || ((su = pw->pw_uid), !(pw = getpwnam(argv[5]))) || ((u = pw->pw_uid), 0)
        || !(gr = getgrnam(argv[4])) || ((sg = gr->gr_gid), !(gr = getgrnam(argv[6]))) || ((gid = gr->gr_gid), 0)) {
        fprintf(stderr, "socket-unit: a user or group is unknown\n");
        return 1;
    }
    char dir[sizeof(((struct sockaddr_un *)0)->sun_path)];
    snprintf(dir, sizeof dir, "%s", argv[1]);
    char *slash = strrchr(dir, '/');
    if (slash && slash != dir) {
        *slash = 0;
        mkdir(dir, 0755);
        chmod(dir, 0755);
    }
    int s = socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un a = {.sun_family = AF_UNIX};
    snprintf(a.sun_path, sizeof a.sun_path, "%s", argv[1]);
    unlink(argv[1]);
    if (bind(s, (struct sockaddr *)&a, sizeof a) || listen(s, 64)) {
        perror("socket-unit: socket");
        return 1;
    }
    if (chown(argv[1], su, sg) || chmod(argv[1], (mode_t)strtol(argv[2], NULL, 8))) {
        perror("socket-unit: owner or mode");
        return 1;
    }
    if (s != 3) {
        dup2(s, 3);
        close(s);
    }
    if (setgroups(1, &gid) || setgid(gid) || setuid(u)) {
        perror("socket-unit: user");
        return 1;
    }
    char pid[16];
    snprintf(pid, sizeof pid, "%d", getpid());
    setenv("LISTEN_PID", pid, 1);
    setenv("LISTEN_FDS", "1", 1);
    execv(argv[7], argv + 7);
    perror("socket-unit: exec");
    return 1;
}
