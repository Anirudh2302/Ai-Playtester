using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Builds "Glitch Garden" level 1 from Resources/level1.txt at runtime. The same map drives the
    /// Python mock game, so the agent and oracles see identical layouts in both.
    /// Legend: # wall, W wall with seeded collider gap, C coin, X cursed coin, K key, D door, E exit,
    /// F particle garden, M moving platform, N enemy, R checkpoint, @ spawn.
    /// </summary>
    public class LevelBuilder : MonoBehaviour
    {
        public string[] Map { get; private set; }
        public int Width => Map[0].Length;
        public int Height => Map.Length;
        public Vector2 Spawn { get; private set; }
        public Vector2 KeyCheckpoint { get; private set; }
        public float[,] Solid { get; private set; }

        Transform root;
        Collider2D[] wallGap;

        public Vector2 TileCenter(int c, int r) => new Vector2(c + 0.5f, Height - 1 - r + 0.5f);

        public void Build()
        {
            Map = Resources.Load<TextAsset>("level1").text.Replace("\r", "").Trim().Split('\n');
            if (root) Destroy(root.gameObject);
            root = new GameObject("Level").transform;
            Solid = new float[Width, Height];
            var gaps = new System.Collections.Generic.List<Collider2D>();
            var friction0 = new PhysicsMaterial2D("NoFriction") { friction = 0f };

            for (int r = 0; r < Height; r++)
            for (int c = 0; c < Width; c++)
            {
                char ch = Map[r][c];
                var p = TileCenter(c, r);
                switch (ch)
                {
                    case '#': case 'W':
                        var t = Tile("tile", p, new Color(0.36f, 0.25f, 0.2f), friction0);
                        Solid[c, r] = 1f;
                        if (ch == 'W') gaps.Add(t.GetComponent<Collider2D>());
                        break;
                    case 'D':
                        Tile("door", p, new Color(0.6f, 0.35f, 0.08f), friction0).AddComponent<Door>();
                        Solid[c, r] = 1f;
                        break;
                    case 'C': case 'X':
                        Trigger("coin", p, Art.Circle, new Color(1f, 0.82f, 0.15f), 0.5f).AddComponent<Coin>().cursed = ch == 'X';
                        break;
                    case 'K':
                        Trigger("key", p, Art.Square, new Color(0.95f, 0.95f, 0.45f), 0.5f).AddComponent<KeyPickup>();
                        KeyCheckpoint = p + Vector2.left * 2f;
                        break;
                    case 'E': Trigger("exit", p, Art.Square, new Color(0.15f, 0.8f, 0.35f), 1f).AddComponent<Exit>(); break;
                    case 'R': Trigger("checkpoint", p, Art.Square, new Color(0.3f, 0.6f, 1f, 0.5f), 0.6f).AddComponent<Checkpoint>(); break;
                    case 'N':
                        Trigger("enemy", p, Art.Square, Color.white, 0.8f).AddComponent<Enemy>();
                        break;
                    case 'M':
                        var m = Tile("moving_platform", p, new Color(0.3f, 0.3f, 0.35f), friction0);
                        m.transform.localScale = new Vector3(3f, 0.4f, 1f);
                        m.AddComponent<Rigidbody2D>();
                        m.AddComponent<MovingPlatform>();
                        break;
                    case '@': Spawn = p; break;
                }
            }
            wallGap = gaps.ToArray();
            ApplyBugs();
            BugFlags.Changed -= ApplyBugs;
            BugFlags.Changed += ApplyBugs;

            // Named zones the playtester reports (same rectangles as the Python mock).
            ZoneRect("sealed_room", 13, 10, 16, 11);
            ZoneRect("trap", 21, 12, 21, 12);
            var garden = ZoneRect("particle_garden", 24, 9, 27, 11);
            garden.AddComponent<ParticleGarden>();
        }

        void ApplyBugs()
        {
            // Seeded bug 1: the W wall tiles lose their colliders.
            foreach (var col in wallGap) if (col) col.enabled = !BugFlags.On(BugFlags.WallGap);
        }

        GameObject Tile(string name, Vector2 p, Color color, PhysicsMaterial2D mat)
        {
            var go = new GameObject(name);
            go.transform.SetParent(root, false);
            go.transform.position = p;
            Art.Paint(go, Art.Square, color);
            go.AddComponent<BoxCollider2D>().sharedMaterial = mat;
            return go;
        }

        GameObject Trigger(string name, Vector2 p, Sprite sprite, Color color, float size)
        {
            var go = new GameObject(name);
            go.transform.SetParent(root, false);
            go.transform.position = p;
            go.transform.localScale = Vector3.one * size;
            Art.Paint(go, sprite, color, 1);
            go.AddComponent<BoxCollider2D>().isTrigger = true;
            return go;
        }

        GameObject ZoneRect(string zoneName, int c0, int r0, int c1, int r1)
        {
            var go = new GameObject("zone_" + zoneName);
            go.transform.SetParent(root, false);
            var a = TileCenter(c0, r1); var b = TileCenter(c1, r0);
            go.transform.position = (a + b) / 2f;
            var box = go.AddComponent<BoxCollider2D>();
            box.isTrigger = true;
            box.size = new Vector2(c1 - c0 + 1, r1 - r0 + 1);
            go.layer = LayerMask.NameToLayer("Ignore Raycast");
            go.AddComponent<Zone>().zoneName = zoneName;
            return go;
        }
    }
}
