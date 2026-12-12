using System.Collections.Generic;
using UnityEngine;
using UnityEngine.Rendering;
using UnityEngine.Rendering.Universal;

namespace GlitchCity
{
    /// <summary>Everything the builder made that the game logic needs to switch or move.</summary>
    public sealed class CityObjects
    {
        public Transform root;
        public Collider holeFloor, marketCollider;
        public GameObject fence, door, coin, key;
        public Renderer billboardPanel;
        public readonly List<KeyValuePair<CityBox, GameObject>> solids = new List<KeyValuePair<CityBox, GameObject>>();
    }

    /// <summary>
    /// Builds the whole city from the layout at startup: no scene setup, no prefabs. Materials come from
    /// Resources/CityMaterials (made by the editor setup from CC0 Poly Haven textures); a plain colour stands in for
    /// any that are missing, so the game always runs.
    /// </summary>
    public static class CityBuilder
    {
        public const int PlayerLayer = 2;   // "Ignore Raycast": the camera and the navmesh skip the player

        static readonly Dictionary<string, Material> Cache = new Dictionary<string, Material>();

        // metres per texture repeat
        static readonly Dictionary<string, float> UvMetres = new Dictionary<string, float>
        {
            ["asphalt"] = 6f, ["cobble"] = 3f, ["grass"] = 5f, ["pavement"] = 4f, ["pavement_dark"] = 4f, ["brick"] = 3f,
            ["plaster"] = 4f, ["concrete"] = 4f, ["metal"] = 2.5f, ["metal_dark"] = 2.5f, ["wood"] = 1.2f, ["bark"] = 2f,
        };

        public static readonly Dictionary<string, Color> Fallback = new Dictionary<string, Color>
        {
            ["asphalt"] = new Color(.23f, .23f, .24f), ["cobble"] = new Color(.46f, .43f, .39f), ["grass"] = new Color(.26f, .42f, .18f),
            ["pavement"] = new Color(.56f, .55f, .53f), ["pavement_dark"] = new Color(.42f, .41f, .4f), ["brick"] = new Color(.56f, .3f, .22f),
            ["plaster"] = new Color(.83f, .79f, .71f), ["concrete"] = new Color(.6f, .6f, .58f), ["metal"] = new Color(.5f, .52f, .55f),
            ["metal_dark"] = new Color(.18f, .18f, .2f), ["wood"] = new Color(.55f, .4f, .25f), ["bark"] = new Color(.3f, .22f, .15f),
            ["leaves"] = new Color(.2f, .38f, .14f), ["vending"] = new Color(.7f, .08f, .08f), ["vending_panel"] = new Color(.9f, .9f, .95f),
            ["glass"] = new Color(.12f, .16f, .2f), ["water"] = new Color(.08f, .2f, .24f), ["billboard"] = new Color(.15f, .35f, .75f),
            ["billboard_broken"] = new Color(1f, 0f, 1f), ["player"] = new Color(.15f, .45f, .85f), ["visor"] = new Color(.05f, .05f, .06f),
            ["coin"] = new Color(1f, .78f, .2f), ["key"] = new Color(1f, .95f, .4f), ["lamp_head"] = new Color(1f, .95f, .8f),
        };

        public static Material Mat(string slot)
        {
            if (Cache.TryGetValue(slot, out var m) && m != null) return m;
            m = Resources.Load<Material>("CityMaterials/" + slot);
            if (m == null)
            {
                var shader = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
                m = new Material(shader) { name = slot + " (fallback)" };
                var c = Fallback.TryGetValue(slot, out var col) ? col : Color.gray;
                m.color = c;
                if (m.HasProperty("_BaseColor")) m.SetColor("_BaseColor", c);
            }
            Cache[slot] = m;
            return m;
        }

        static float Uv(string slot) => UvMetres.TryGetValue(slot, out var u) ? u : 3f;

        static GameObject MeshObject(string name, Transform parent, Mesh mesh, Material mat, Vector3 position, bool collider)
        {
            var go = new GameObject(name);
            go.transform.SetParent(parent, false);
            go.transform.localPosition = position;
            go.AddComponent<MeshFilter>().sharedMesh = mesh;
            var r = go.AddComponent<MeshRenderer>();
            r.sharedMaterial = mat;
            if (collider) go.AddComponent<BoxCollider>();
            return go;
        }

        static GameObject Primitive(PrimitiveType type, string name, Transform parent, Vector3 pos, Vector3 scale, string mat)
        {
            var go = GameObject.CreatePrimitive(type);
            Object.Destroy(go.GetComponent<Collider>());
            go.name = name;
            go.transform.SetParent(parent, false);
            go.transform.localPosition = pos;
            go.transform.localScale = scale;
            go.GetComponent<Renderer>().sharedMaterial = Mat(mat);
            return go;
        }

        public static CityObjects Build(CityLayout L)
        {
            var o = new CityObjects { root = new GameObject("City").transform };
            BuildGround(L, o);
            foreach (var box in L.boxes) BuildBox(box, o);
            BuildBillboard(L, o);
            o.coin = Pickup("coin", new Vector3(L.coin.x, 1f, L.coin.y), o.root, true);
            o.key = Pickup("key", new Vector3(L.key.x, 1f, L.key.y), o.root, false);
            BuildEnvironment();
            return o;
        }

        static void BuildGround(CityLayout L, CityObjects o)
        {
            float hx = L.size.x / 2, hz = L.size.y / 2;
            var h = L.hole;
            // The floor is five slabs around the alley hole plus the hole's own slab, so bug 1 can drop one collider.
            var slabs = new[]
            {
                new GroundRect(new List<object> { -hx, -hz, hx, h.z0 }),
                new GroundRect(new List<object> { -hx, h.z1, hx, hz }),
                new GroundRect(new List<object> { -hx, h.z0, h.x0, h.z1 }),
                new GroundRect(new List<object> { h.x1, h.z0, hx, h.z1 }),
            };
            var ground = new GameObject("Ground").transform;
            ground.SetParent(o.root, false);
            for (int i = 0; i < slabs.Length; i++) Slab($"floor_{i}", slabs[i], ground, true);
            o.holeFloor = Slab("floor_alley_patch", h, ground, true).GetComponent<Collider>();

            // Surfaces: a few millimetres above the slabs, drawn in layout order.
            float y = 0.004f;
            foreach (var s in L.surfaces)
            {
                var sz = s.rect.Size;
                MeshObject("surface_" + s.name, ground, CityMesh.Ground(sz.x, sz.y, Uv(s.mat), new Vector2(s.rect.x0, s.rect.z0)),
                           Mat(s.mat), s.rect.Center(y), false);
                y += 0.003f;
            }
            var c = L.canal.Size;
            var water = MeshObject("canal_water", ground, CityMesh.Ground(c.x, c.y, 4f, Vector2.zero), Mat("water"), L.canal.Center(0.03f), false);
            water.GetComponent<Renderer>().shadowCastingMode = ShadowCastingMode.Off;
        }

        static GameObject Slab(string name, GroundRect r, Transform parent, bool render)
        {
            var size = new Vector3(r.x1 - r.x0, 0.5f, r.z1 - r.z0);
            var go = MeshObject(name, parent, CityMesh.Box(size, Uv("pavement")), Mat("pavement"), r.Center(-0.25f), true);
            go.GetComponent<Renderer>().enabled = render;
            return go;
        }

        static void BuildBox(CityBox b, CityObjects o)
        {
            switch (b.kind)
            {
                case "collider_only":   // bug 2: a collider nobody can see
                {
                    var go = new GameObject(b.name);
                    go.transform.SetParent(o.root, false);
                    go.transform.localPosition = b.Center;
                    go.AddComponent<BoxCollider>().size = b.Size;
                    o.fence = go;
                    o.solids.Add(new KeyValuePair<CityBox, GameObject>(b, go));
                    return;
                }
                case "tree":
                {
                    var c = b.rect.Center();
                    var trunk = Primitive(PrimitiveType.Cylinder, b.name, o.root, c + Vector3.up * 2.5f, new Vector3(0.45f, 2.5f, 0.45f), "bark");
                    trunk.AddComponent<CapsuleCollider>();
                    var rnd = new System.Random(b.name.GetHashCode());
                    for (int i = 0; i < 4; i++)
                    {
                        var p = new Vector3((float)rnd.NextDouble() - .5f, 0, (float)rnd.NextDouble() - .5f) * 1.6f;
                        float s = 2.6f + (float)rnd.NextDouble() * 1.2f;
                        Primitive(PrimitiveType.Sphere, "leaves", o.root, c + p + Vector3.up * (5f + i * 0.5f), Vector3.one * s, "leaves");
                    }
                    o.solids.Add(new KeyValuePair<CityBox, GameObject>(b, trunk));
                    return;
                }
                case "lamp":
                {
                    var post = MeshObject(b.name, o.root, CityMesh.Box(b.Size, 2f), Mat(b.mat), b.Center, true);
                    Primitive(PrimitiveType.Cube, "lamp_head", post.transform, new Vector3(0, b.h / 2 + 0.1f, 0), new Vector3(0.6f, 0.15f, 0.6f), "lamp_head");
                    o.solids.Add(new KeyValuePair<CityBox, GameObject>(b, post));
                    return;
                }
            }

            var obj = MeshObject(b.name, o.root, CityMesh.Box(b.Size, Uv(b.mat)), Mat(b.mat), b.Center, true);
            o.solids.Add(new KeyValuePair<CityBox, GameObject>(b, obj));
            if (b.kind == "building" && b.h >= 7 && !b.name.StartsWith("wall"))
            {
                var win = MeshObject("windows", obj.transform, CityMesh.Windows(b.Size), Mat("glass"), Vector3.zero, false);
                win.GetComponent<Renderer>().shadowCastingMode = ShadowCastingMode.Off;
            }
            if (b.name == "market_hall") o.marketCollider = obj.GetComponent<Collider>();
            if (b.kind == "door") o.door = obj;
            if (b.kind == "vending")
            {
                var panel = Primitive(PrimitiveType.Quad, "vending_front", obj.transform, new Vector3(0, 0.15f, -b.Size.z / 2 - 0.01f),
                                      new Vector3(0.7f, 1.3f, 1f), "vending_panel");
                panel.transform.localRotation = Quaternion.identity;   // a quad faces -z: the side the player walks up to
            }
        }

        static void BuildBillboard(CityLayout L, CityObjects o)
        {
            var at = new Vector3(L.billboard.x, 0, L.billboard.y);
            var bb = new GameObject("billboard").transform;
            bb.SetParent(o.root, false);
            bb.localPosition = at;
            MeshObject("post_l", bb, CityMesh.Box(new Vector3(0.15f, 2.6f, 0.15f), 2f), Mat("metal_dark"), new Vector3(-1.7f, 1.3f, 0), false);
            MeshObject("post_r", bb, CityMesh.Box(new Vector3(0.15f, 2.6f, 0.15f), 2f), Mat("metal_dark"), new Vector3(1.7f, 1.3f, 0), false);
            var panel = MeshObject("billboard_panel", bb, CityMesh.Box(new Vector3(4f, 2.2f, 0.15f), 4f), Mat("billboard"), new Vector3(0, 3.6f, 0), false);
            o.billboardPanel = panel.GetComponent<Renderer>();
        }

        static GameObject Pickup(string slot, Vector3 at, Transform parent, bool coin)
        {
            var root = new GameObject(slot);
            root.transform.SetParent(parent, false);
            root.transform.localPosition = at;
            if (coin)
                Primitive(PrimitiveType.Cylinder, "disc", root.transform, Vector3.zero, new Vector3(0.7f, 0.05f, 0.7f), slot)
                    .transform.localRotation = Quaternion.Euler(90, 0, 0);
            else
            {
                Primitive(PrimitiveType.Cube, "blade", root.transform, new Vector3(0, -0.15f, 0), new Vector3(0.1f, 0.45f, 0.06f), slot);
                Primitive(PrimitiveType.Sphere, "bow", root.transform, new Vector3(0, 0.15f, 0), new Vector3(0.28f, 0.28f, 0.08f), slot);
            }
            root.AddComponent<Spinner>();
            return root;
        }

        static void BuildEnvironment()
        {
            var sun = Object.FindFirstObjectByType<Light>();
            if (sun == null || sun.type != LightType.Directional) sun = new GameObject("Sun").AddComponent<Light>();
            sun.type = LightType.Directional;
            sun.intensity = 1.6f;
            sun.color = new Color(1f, 0.96f, 0.9f);
            sun.shadows = LightShadows.Soft;
            sun.transform.rotation = Quaternion.Euler(42f, -38f, 0f);
            RenderSettings.sun = sun;

            var sky = Resources.Load<Material>("CityMaterials/sky");
            if (sky != null)
            {
                RenderSettings.skybox = sky;
                RenderSettings.ambientMode = AmbientMode.Skybox;
                RenderSettings.ambientIntensity = 1f;
            }
            else
            {
                RenderSettings.ambientMode = AmbientMode.Trilight;
                RenderSettings.ambientSkyColor = new Color(.62f, .7f, .85f);
                RenderSettings.ambientEquatorColor = new Color(.5f, .5f, .5f);
                RenderSettings.ambientGroundColor = new Color(.3f, .28f, .25f);
            }
            RenderSettings.fog = true;
            RenderSettings.fogMode = FogMode.Linear;
            RenderSettings.fogColor = new Color(.74f, .79f, .85f);
            RenderSettings.fogStartDistance = 70f;
            RenderSettings.fogEndDistance = 260f;
            DynamicGI.UpdateEnvironment();

            var volume = new GameObject("Post Processing").AddComponent<Volume>();
            volume.isGlobal = true;
            volume.priority = 10;
            var profile = ScriptableObject.CreateInstance<VolumeProfile>();
            profile.Add<Tonemapping>(true).mode.Override(TonemappingMode.ACES);
            var bloom = profile.Add<Bloom>(true);
            bloom.intensity.Override(0.25f);
            bloom.threshold.Override(1.1f);
            var grade = profile.Add<ColorAdjustments>(true);
            grade.postExposure.Override(0.2f);
            grade.contrast.Override(8f);
            volume.sharedProfile = profile;
        }
    }

    /// <summary>Turns pickups slowly; uses game time, so it freezes with the rest of the game in lockstep.</summary>
    public sealed class Spinner : MonoBehaviour
    {
        void Update() => transform.Rotate(0f, 90f * Time.deltaTime, 0f, Space.World);
    }
}
