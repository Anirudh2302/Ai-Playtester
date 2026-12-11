using UnityEngine;

namespace Playtester
{
    /// <summary>Generates simple original placeholder art at runtime, so the project needs no asset imports.</summary>
    public static class Art
    {
        static Sprite square, circle, checker;

        // Use Unity's == null (not ??=): sprites made at runtime are destroyed when play mode ends, and with
        // "Enter Play Mode Options" (no domain reload) the dead C# reference would otherwise be reused.
        public static Sprite Square => square != null ? square : (square = Make(16, (x, y) => Color.white));
        public static Sprite Circle => circle != null ? circle : (circle = Make(32, (x, y) =>
            (new Vector2(x - 15.5f, y - 15.5f).magnitude < 15f) ? Color.white : Color.clear));
        // The classic "missing texture" look, used by seeded bug 9.
        public static Sprite Checker => checker != null ? checker : (checker = Make(16, (x, y) =>
            ((x / 4 + y / 4) % 2 == 0) ? Color.magenta : Color.black));

        static Material spriteMaterial;
        static Material SpriteMaterial => spriteMaterial != null ? spriteMaterial
            : (spriteMaterial = new Material(Shader.Find("Sprites/Default")));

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
            r.sharedMaterial = SpriteMaterial;
            r.color = color;
            r.sortingOrder = order;
            return r;
        }
    }
}
