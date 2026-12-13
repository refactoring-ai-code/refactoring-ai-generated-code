using Xunit;

namespace Genesis.Fixture;

public class CalculatorTests
{
    [Fact]
    public void Negative() => Assert.Equal(0, Calculator.Clamp(-2));

    [Fact]
    public void Nonnegative() => Assert.Equal(4, Calculator.Clamp(4));
}
