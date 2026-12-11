using UnityEngine;

namespace Playtester
{
    /// <summary>Generates simple original placeholder art at runtime, so the project needs no asset imports.</summary>
    public static class Art
    {
        static Sprite square, circle, checker;

        public static Sprite Square => square ??= Make(16, (x, y) => Color.white);
        public static Sprite Circle => circle ??= Make(32, (x, y) =>
            (new Vector2(x - 15.5f, y - 15.5f).magnitude < 15f) ? Color.white : Color.clear);
        // The classic "missing texture" look, used by seeded bug 9.
        public static Sprite Checker => checker ??= Make(16, (x, y) =>
            ((x / 4 + y / 4) % 2 == 0) ? Color.magenta : Color.black);

        static Sprite Make(int size, System.Func<int, int, Color> f)
        {
            var tex = new Texture2D(size, size) { filterMode = FilterMode.Point };
            for (int y = 0; y < size; y++)
                for (int x = 0; x < size; x++) tex.SetPixel(x, y, f(x, y));
            tex.Apply();
            return Sprite.Create(tex, new Rect(0, 0, size, size), new Vector2(0.5f, 0.5f), size);
        }

        public static SpriteRenderer Paint(GameObject go, Sprite sprite, Color color, int order = 0)
        {
            var r = go.AddComponent<SpriteRenderer>();
            r.sprite = sprite;
            r.color = color;
            r.sortingOrder = order;
            return r;
        }
    }
}
