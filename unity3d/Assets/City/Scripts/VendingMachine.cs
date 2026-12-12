namespace GlitchCity
{
    /// <summary>
    /// Seeded bug 7 lives here as a real code defect, not a flag check in the game loop: with the bug on, Dispense
    /// forgets to restock, so the second use dereferences null and throws a genuine NullReferenceException that the
    /// SDK picks up from the Unity log, exactly as it would in a shipped game.
    /// </summary>
    public sealed class VendingMachine
    {
        sealed class Item { public readonly string Name; public Item(string name) { Name = name; } }

        Item stock = new Item("Fizz Cola");
        public bool forgetToRestock;   // bug 7
        public int uses;

        public string Dispense()
        {
            var item = stock;
            stock = forgetToRestock ? null : new Item("Fizz Cola");
            uses++;
            return item.Name;   // NullReferenceException on the second use when bug 7 is on
        }

        public void Restock() { stock = new Item("Fizz Cola"); uses = 0; }
    }
}
