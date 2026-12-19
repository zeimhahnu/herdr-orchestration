// Small dependency-free fixture for the Go check recipe.
package recipe

import "os"

func Add(left, right int) int {
	return left + right
}

func Failing() bool {
	return os.Getenv("RECIPE_FIXTURE_FAIL") == "1"
}
