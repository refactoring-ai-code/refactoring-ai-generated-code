package fixture_test

import (
	"testing"

	"example.org/genesis/f14go"
	"github.com/google/uuid"
)

func TestNegative(t *testing.T) {
	if fixture.Normalize(-1) != 0 {
		t.Fatal("negative inputs must normalize to zero")
	}
}

func TestNonnegative(t *testing.T) {
	if fixture.Normalize(7) != 7 || uuid.MustParse("00000000-0000-0000-0000-000000000000") != uuid.Nil {
		t.Fatal("nonnegative inputs and the pinned UUID dependency must preserve their values")
	}
}
