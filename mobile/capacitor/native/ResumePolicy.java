package io.pruvs.core;

/** Activity-local. Never persist a camera exception across process recreation. */
final class ResumePolicy {
    private static final long GRACE_MS = 60_000L;
    private Integer fileRequest;
    private boolean fileReturned;
    private long stoppedAt = -1;
    private boolean lockRequired;

    void fileStarted(int request) { fileRequest = request; }
    void fileFailed(int request) {
        if (fileRequest != null && request == fileRequest) fileRequest = null;
    }
    void result(int request, boolean success) {
        if (fileRequest != null && request == fileRequest) {
            fileReturned = success;
            fileRequest = null;
        }
    }
    void stopped(long now) {
        if (stoppedAt < 0) stoppedAt = now;
    }
    void screenOff() { lockRequired = true; }
    void resumed(long now, boolean keyguard) {
        lockRequired |= keyguard || (stoppedAt >= 0 && now - stoppedAt >= GRACE_MS && !fileReturned);
        stoppedAt = -1;
        fileReturned = false;
        fileRequest = null;
    }
    boolean takeLock() {
        boolean required = lockRequired;
        lockRequired = false;
        return required;
    }
}
