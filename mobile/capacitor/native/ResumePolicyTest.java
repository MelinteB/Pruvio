package io.pruvs.core;
public final class ResumePolicyTest {
    static void check(boolean actual, boolean expected) {
        if (actual != expected) throw new AssertionError("Expected lock = " + expected);
    }
    public static void main(String[] args) {
        ResumePolicy policy = new ResumePolicy();
        policy.stopped(0);
        policy.resumed(59999, false);
        check(policy.takeLock(), false);
        policy.stopped(60000);
        policy.resumed(120000, false);
        check(policy.takeLock(), true);
        policy.fileStarted(65537);
        policy.stopped(0);
        policy.result(65537, true);
        policy.resumed(180000, false);
        check(policy.takeLock(), false);
        policy.stopped(180000);
        policy.resumed(240000, false);
        check(policy.takeLock(), true);
        for (int scenario = 0; scenario < 5; scenario++) {
            policy.fileStarted(20);
            if (scenario == 0) policy.fileFailed(20);
            policy.stopped(0);
            if (scenario == 1) policy.screenOff();
            policy.result(scenario == 2 ? 21 : 20, scenario != 3);
            policy.resumed(90000, scenario == 4);
            check(policy.takeLock(), true);
            check(policy.takeLock(), false);
        }
        policy.screenOff();
        policy.resumed(1, false);
        check(policy.takeLock(), true);
    }
}
