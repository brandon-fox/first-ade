public class ResilienceBackoff {
    // @axiom
    // @requires attempt >= 0
    // @ensures result >= 1 && result <= 1024
    public static int delayUnitsCapped(int attempt) {
        int capped = attempt;
        if (capped > 10) {
            capped = 10;
        }
        return 1 << capped;
    }

    // @axiom
    // @requires attempt >= 0 && attempt <= 35
    // @ensures result >= 1
    public static int delayUnitsBuggy(int attempt) {
        return 1 << attempt;
    }

    // @axiom
    // @ensures result >= 0
    public static int absDeltaBuggy(int delta) {
        return Math.abs(delta);
    }

    // @axiom
    // @ensures result >= 0
    public static long absDeltaSafe(int delta) {
        long wide = (long) delta;
        if (wide < 0) {
            return -wide;
        }
        return wide;
    }

    // @axiom
    // @requires version >= 0 && version < 2147483647
    // @ensures result == version + 1 && result > version
    public static int nextVersionSafe(int version) {
        return Math.addExact(version, 1);
    }
}
