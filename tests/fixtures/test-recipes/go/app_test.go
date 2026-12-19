package recipe

import "testing"

func TestAdd(t *testing.T) {
	if got := Add(2, 3); got != 5 {
		t.Fatalf("Add(2, 3) = %d, want 5", got)
	}
}

func TestFailureSwitchIsOff(t *testing.T) {
	if Failing() {
		t.Fatal("RECIPE_FIXTURE_FAIL=1 requested a controlled failure")
	}
}
