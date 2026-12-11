using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Builds a "Glitch Garden" level from Resources/level{N}.txt at runtime. The same map drives the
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

        // Which level file to load: Resources/level{N}.txt. Set with "-level N" on the command line (default 1).
        public static int CurrentLevel = 1;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ReadLevelArg()
        {
            CurrentLevel = 1;
            var args = System.Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (args[i] == "-level" && int.TryParse(args[i + 1], out var n) && n > 0) CurrentLevel = n;
#if UNITY_WEBGL && !UNITY_EDITOR
            // Browser demo: ?level=2 in the page URL.
            var m = System.Text.RegularExpressions.Regex.Match(Application.absoluteURL ?? "", @"[?&]level=(\d+)");
            if (m.Success && int.TryParse(m.Groups[1].Value, out var lv) && lv > 0) CurrentLevel = lv;
#endif
        }

        // Named zones and debug teleports come from the level file's footer, so each level carries its own
        // QA hooks (the Python side reads the same file): "zone name c0 r0 c1 r1" and "tp name col row",
        // tiles counted from the top-left.
        readonly System.Collections.Generic.Dictionary<string, Vector2Int> teleportTiles =
            new System.Collections.Generic.Dictionary<string, Vector2Int>();
        readonly System.Collections.Generic.List<(string name, int c0, int r0, int c1, int r1)> zones =
            new System.Collections.Generic.List<(string, int, int, int, int)>();

        public bool TryTeleport(string name, out Vector2 at)
        {
            at = Spawn;
            if (name == null || !teleportTiles.TryGetValue(name, out var t)) return false;
            at = TileCenter(t.x, t.y);
            return true;
        }

        void Load(int level)
        {
            var asset = Resources.Load<TextAsset>("level" + level);
            if (asset == null) { Debug.LogWarning("Playtester: level" + level + " not found, using level1"); asset = Resources.Load<TextAsset>("level1"); }
            var rows = new System.Collections.Generic.List<string>();
            teleportTiles.Clear(); zones.Clear();
            foreach (var raw in asset.text.Replace("\r", "").Split('\n'))
            {
                var line = raw.Trim();
                if (line.Length == 0) continue;
                var f = line.Split(' ');
                if (f[0] == "zone" && f.Length == 6)
                    zones.Add((f[1], int.Parse(f[2]), int.Parse(f[3]), int.Parse(f[4]), int.Parse(f[5])));
                else if (f[0] == "tp" && f.Length == 4)
                    teleportTiles[f[1]] = new Vector2Int(int.Parse(f[2]), int.Parse(f[3]));
                else
                    rows.Add(line);
            }
            Map = rows.ToArray();
        }

        public float[,] Solid { get; private set; }

        Transform root;
        Collider2D[] wallGap;

        public Vector2 TileCenter(int c, int r) => new Vector2(c + 0.5f, Height - 1 - r + 0.5f);

        public void Build()
        {
            Load(CurrentLevel);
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
            foreach (var z in zones)
            {
                var go = ZoneRect(z.name, z.c0, z.r0, z.c1, z.r1);
                if (z.name == "particle_garden") go.AddComponent<ParticleGarden>();
            }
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
