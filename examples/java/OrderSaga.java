public class OrderSaga {
    // States: 0=CREATED, 1=RESERVED, 2=PAID, 3=SHIPPED, 4=COMPLETED, 5=CANCELLED

    // @axiom
    // @requires state >= 0 && state <= 5 && target >= 0 && target <= 5
    // @ensures (state != 4 && state != 5) || result == state
    public static int transition(int state, int target) {
        if (state == 4 || state == 5) {
            return state;
        }
        return target;
    }

    // @axiom
    // @requires state >= 0 && state <= 5
    // @ensures state != 5 || result == 5
    public static int refundAfterCancelBuggy(int state) {
        if (state == 4) {
            return 4;
        }
        return 0;
    }
}
