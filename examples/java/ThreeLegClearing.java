public class ThreeLegClearing {
    // @axiom
    // @requires gross >= 0 && gross <= 1000000000 && feeBps >= 0 && feeBps <= 3000
    // @requires taxBps >= 0 && taxBps <= 2000
    // @ensures result >= 0 && result <= gross
    // @ensures result + ((gross * feeBps) / 10000) + ((gross * taxBps) / 10000) == gross
    public static long merchantPayout(long gross, long feeBps, long taxBps) {
        long fee = (gross * feeBps) / 10000;
        long tax = (gross * taxBps) / 10000;
        return gross - fee - tax;
    }
}
