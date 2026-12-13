namespace Genesis.Fixture;

public static class Calculator
{
    public static int Clamp(int value)
    {
        int unused = 1;
        return value < 0 ? 0 : value;
    }
}
