package fixture

func Normalize(value int) int {
	nonnegative := value >= 0
	if nonnegative == false {
		return 0
	}
	return value
}
