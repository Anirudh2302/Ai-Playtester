using System.Collections.Generic;
using AiPlaytester;
using UnityEngine;

namespace GlitchCity
{
    /// <summary>A rectangle on the ground plane: x0..x1 by z0..z1 (metres).</summary>
    public struct GroundRect
    {
        public float x0, z0, x1, z1;
        public GroundRect(IList<object> r)
        {
            x0 = (float)MiniJson.ToDouble(r[0]); z0 = (float)MiniJson.ToDouble(r[1]);
            x1 = (float)MiniJson.ToDouble(r[2]); z1 = (float)MiniJson.ToDouble(r[3]);
        }
        public bool Contains(float x, float z) => x0 <= x && x <= x1 && z0 <= z && z <= z1;
        public bool ContainsStrict(float x, float z, float r = 0) => x0 - r < x && x < x1 + r && z0 - r < z && z < z1 + r;
        public Vector3 Center(float y = 0) => new Vector3((x0 + x1) / 2, y, (z0 + z1) / 2);
        public Vector2 Size => new Vector2(x1 - x0, z1 - z0);
    }

    public sealed class CityBox
    {
        public string name, kind, mat;
        public GroundRect rect;
        public float h;
        public bool solid = true;
        public int bug;
        public Vector3 Center => rect.Center(h / 2);
        public Vector3 Size => new Vector3(rect.x1 - rect.x0, h, rect.z1 - rect.z0);
    }

    public sealed class CitySurface { public string name, mat; public GroundRect rect; }

    public sealed class CityTeleport { public string name; public Vector3 position; public float yaw; }

    /// <summary>
    /// The city layout from Resources/city_layout.json. The same file drives the Python mock
    /// (playtester/env/mock3d.py), so the mock the agent is developed on and the real game cannot drift apart.
    /// </summary>
    public sealed class CityLayout
    {
        public readonly List<CityBox> boxes = new List<CityBox>();
        public readonly List<CitySurface> surfaces = new List<CitySurface>();
        public readonly List<KeyValuePair<string, GroundRect>> zones = new List<KeyValuePair<string, GroundRect>>();
        public readonly List<CityTeleport> teleports = new List<CityTeleport>();
        public readonly Dictionary<int, string> bugNames = new Dictionary<int, string>();
        public readonly Dictionary<int, string> bugZones = new Dictionary<int, string>();   // bug id -> zone it lives in
        public int level = 1;
        public string mapName = "";
        public string vendingLabel, doorLabel, doorLockedLabel;   // the on-screen "use" prompts
        public GroundRect hole, canal;
        public Vector2 coin, key, billboard, size;
        public Vector3 vendingUse, doorUse, badRespawn, boundsMin, boundsMax;   // *Use: x, z, radius
        public CityTeleport spawn;
        public float killY;
        public float radius, height, walk, sprint, jump, gravity, turn;

        /// <summary>Map 1 is Resources/city_layout.json; map N is city_layoutN.json (2 harbour, 3 campus, 4 and 5 farm).</summary>
        public static CityLayout Load(int level = 1)
        {
            string file = level <= 1 ? "city_layout" : "city_layout" + level;
            var asset = Resources.Load<TextAsset>(file);
            if (asset == null) throw new System.IO.FileNotFoundException($"Resources/{file}.json is missing");
            var root = (IDictionary<string, object>)MiniJson.Parse(asset.text);
            var L = new CityLayout { level = level, mapName = MiniJson.GetString(root, "name", file) };

            foreach (IDictionary<string, object> b in MiniJson.GetList(root, "boxes"))
            {
                L.boxes.Add(new CityBox
                {
                    name = MiniJson.GetString(b, "name"),
                    kind = MiniJson.GetString(b, "kind", "building"),
                    mat = MiniJson.GetString(b, "mat", "concrete"),
                    rect = new GroundRect(new List<object> { b["x0"], b["z0"], b["x1"], b["z1"] }),
                    h = MiniJson.GetFloat(b, "h"),
                    solid = MiniJson.GetBool(b, "solid", true),
                    bug = MiniJson.GetInt(b, "bug"),
                });
            }
            foreach (IDictionary<string, object> s in MiniJson.GetList(root, "surfaces"))
                L.surfaces.Add(new CitySurface { name = MiniJson.GetString(s, "name"), mat = MiniJson.GetString(s, "mat"),
                                                 rect = new GroundRect(MiniJson.GetList(s, "rect")) });
            foreach (IDictionary<string, object> z in MiniJson.GetList(root, "zones"))
                L.zones.Add(new KeyValuePair<string, GroundRect>(MiniJson.GetString(z, "name"), new GroundRect(MiniJson.GetList(z, "rect"))));
            foreach (IDictionary<string, object> t in MiniJson.GetList(root, "teleports"))
                L.teleports.Add(new CityTeleport
                {
                    name = MiniJson.GetString(t, "name"),
                    position = new Vector3(MiniJson.GetFloat(t, "x"), MiniJson.GetFloat(t, "y"), MiniJson.GetFloat(t, "z")),
                    yaw = MiniJson.GetFloat(t, "yaw"),
                });

            L.hole = new GroundRect(MiniJson.GetList(MiniJson.GetObject(root, "hole"), "rect"));
            L.canal = new GroundRect(MiniJson.GetList(root, "canal"));
            L.coin = V2(MiniJson.GetList(root, "coin"));
            L.key = V2(MiniJson.GetList(root, "key"));
            L.billboard = V2(MiniJson.GetList(root, "billboard"));
            L.size = V2(MiniJson.GetList(root, "size"));
            L.vendingUse = V3(MiniJson.GetList(root, "vending_use"));
            L.doorUse = V3(MiniJson.GetList(root, "door_use"));
            L.vendingLabel = MiniJson.GetString(root, "vending_label", "Use vending machine");
            L.doorLabel = MiniJson.GetString(root, "door_label", "Open garage door");
            L.doorLockedLabel = MiniJson.GetString(root, "door_locked_label", "Garage door (locked)");
            L.badRespawn = V3(MiniJson.GetList(root, "bad_respawn"));
            var sp = MiniJson.GetList(root, "spawn");
            L.spawn = new CityTeleport { name = "spawn", position = V3(sp), yaw = (float)MiniJson.ToDouble(sp[3]) };
            var bounds = MiniJson.GetObject(root, "bounds");
            L.boundsMin = V3(MiniJson.GetList(bounds, "min"));
            L.boundsMax = V3(MiniJson.GetList(bounds, "max"));
            L.killY = MiniJson.GetFloat(root, "kill_y", -15);

            var p = MiniJson.GetObject(root, "player");
            L.radius = MiniJson.GetFloat(p, "radius", 0.4f);
            L.height = MiniJson.GetFloat(p, "height", 1.8f);
            L.walk = MiniJson.GetFloat(p, "walk", 4);
            L.sprint = MiniJson.GetFloat(p, "sprint", 8);
            L.jump = MiniJson.GetFloat(p, "jump", 7);
            L.gravity = MiniJson.GetFloat(p, "gravity", 20);
            L.turn = MiniJson.GetFloat(p, "turn", 45);

            var zonesOfBugs = MiniJson.GetObject(root, "bug_zones");
            if (zonesOfBugs != null)
                foreach (var kv in zonesOfBugs)
                    if (int.TryParse(kv.Key, out int id)) L.bugZones[id] = kv.Value as string;

            var bugs = MiniJson.GetObject(root, "bugs");
            if (bugs != null)
                foreach (var kv in bugs)
                    if (int.TryParse(kv.Key, out int id)) L.bugNames[id] = kv.Value as string;
            return L;
        }

        public CityBox Box(string name) => boxes.Find(b => b.name == name);

        static Vector2 V2(IList<object> l) => new Vector2((float)MiniJson.ToDouble(l[0]), (float)MiniJson.ToDouble(l[1]));
        static Vector3 V3(IList<object> l) => new Vector3((float)MiniJson.ToDouble(l[0]), (float)MiniJson.ToDouble(l[1]), (float)MiniJson.ToDouble(l[2]));
    }
}
