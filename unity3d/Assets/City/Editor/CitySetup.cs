using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace GlitchCity.EditorTools
{
    /// <summary>
    /// One-time project setup for Glitch City, run automatically when the editor loads:
    /// makes the City scene (and puts it in Build Settings), and turns the CC0 textures in Assets/City/Textures
    /// (fetched by scripts/fetch_city_assets.py) into URP materials under Resources/CityMaterials.
    /// Menu: Playtester 3D > Build Windows | Rebuild materials | Open City scene.
    /// </summary>
    [InitializeOnLoad]
    public static class CitySetup
    {
        const string Root = "Assets/City";
        public const string TexDir = Root + "/Textures";
        const string MatDir = Root + "/Resources/CityMaterials";
        const string ScenePath = Root + "/City.unity";
        const string BuildPath = "Builds/Windows/GlitchCity.exe";

        struct Spec
        {
            public string slot, tex;
            public Color tint, emission;
            public float smooth, metal;
        }

        static Spec S(string slot, string tex, float smooth, float metal = 0f, Color? tint = null, Color? emission = null) =>
            new Spec { slot = slot, tex = tex, smooth = smooth, metal = metal, tint = tint ?? Color.white, emission = emission ?? Color.black };

        // Textured slots use the fetched texture (tinted); the others, and any texture that is missing, use the
        // builder's fallback colour (CityBuilder.Fallback), so the city always renders.
        static readonly Spec[] Specs =
        {
            S("asphalt", "asphalt", .25f), S("cobble", "cobble", .2f), S("grass", "grass", .05f),
            S("pavement", "pavement", .15f), S("pavement_dark", "pavement", .15f, 0, new Color(.7f, .7f, .7f)),
            S("brick", "brick", .1f), S("plaster", "plaster", .1f), S("concrete", "concrete", .1f),
            S("metal", "metal", .45f, .6f), S("metal_dark", "metal", .5f, .7f, new Color(.35f, .35f, .38f)),
            S("wood", "wood", .15f), S("bark", "bark", .05f), S("leaves", "leaves", .1f),
            S("vending", null, .6f, .2f), S("vending_panel", null, .8f, 0, null, new Color(.55f, .6f, .65f)),
            S("glass", null, .93f, .2f), S("water", null, .95f), S("billboard", null, .4f),
            S("player", null, .45f), S("visor", null, .9f),
            S("coin", null, .85f, 1f, null, new Color(.35f, .26f, .04f)), S("key", null, .7f, .8f, null, new Color(.45f, .4f, .08f)),
            S("lamp_head", null, .5f, 0, null, new Color(2.4f, 2.2f, 1.7f)),
        };

        static CitySetup()
        {
            EditorApplication.delayCall += () =>
            {
                if (EditorApplication.isPlayingOrWillChangePlaymode) return;
                EnsureMaterials();
                EnsureScene();
            };
        }

        [MenuItem("Playtester 3D/Open City scene")]
        static void OpenScene()
        {
            EnsureScene();
            if (EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) EditorSceneManager.OpenScene(ScenePath);
        }

        static void EnsureScene()
        {
            if (!File.Exists(ScenePath))
            {
                if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
                var scene = EditorSceneManager.NewScene(NewSceneSetup.EmptyScene, NewSceneMode.Single);
                EditorSceneManager.SaveScene(scene, ScenePath);
                Debug.Log("[Glitch City] created " + ScenePath + ": press Play to start the city");
            }
            var scenes = EditorBuildSettings.scenes.Where(s => s.path != ScenePath).ToList();
            scenes.Insert(0, new EditorBuildSettingsScene(ScenePath, true));
            if (EditorBuildSettings.scenes.Length == 0 || EditorBuildSettings.scenes[0].path != ScenePath)
                EditorBuildSettings.scenes = scenes.ToArray();
        }

        [MenuItem("Playtester 3D/Rebuild materials")]
        public static void EnsureMaterials()
        {
            Directory.CreateDirectory(MatDir);
            var lit = Shader.Find("Universal Render Pipeline/Lit") ?? Shader.Find("Standard");
            foreach (var s in Specs)
            {
                Texture2D albedo = null, normal = null;
                if (s.tex != null)
                {
                    albedo = AssetDatabase.LoadAssetAtPath<Texture2D>($"{TexDir}/{s.tex}_diff.jpg");
                    normal = AssetDatabase.LoadAssetAtPath<Texture2D>($"{TexDir}/{s.tex}_nor.jpg");
                }
                var m = LoadOrCreate($"{MatDir}/{s.slot}.mat", lit);
                Color baseColor = albedo != null ? s.tint : FallbackColor(s.slot);
                m.SetColor("_BaseColor", baseColor);
                m.color = baseColor;
                m.SetTexture("_BaseMap", albedo);
                m.mainTexture = albedo;
                if (normal != null) { m.SetTexture("_BumpMap", normal); m.SetFloat("_BumpScale", 1f); m.EnableKeyword("_NORMALMAP"); }
                else { m.SetTexture("_BumpMap", null); m.DisableKeyword("_NORMALMAP"); }
                m.SetFloat("_Smoothness", s.smooth);
                m.SetFloat("_Metallic", s.metal);
                if (s.emission.maxColorComponent > 0)
                {
                    m.EnableKeyword("_EMISSION");
                    m.SetColor("_EmissionColor", s.emission);
                }
                EditorUtility.SetDirty(m);
            }

            // Bug 9: the billboard's texture reference is lost and the placeholder shows: the magenta and black
            // "missing texture" checker. (A material on a shader URP cannot draw is pink only in the Editor and in
            // development builds; release builds skip drawing it, so that version of the bug just hides the board.)
            var broken = LoadOrCreate($"{MatDir}/billboard_broken.mat", lit);
            broken.SetTexture("_BaseMap", MissingTextureChecker());
            broken.SetColor("_BaseColor", Color.white);
            broken.SetFloat("_Smoothness", .2f);
            broken.SetFloat("_Metallic", 0f);
            broken.SetTextureScale("_BaseMap", new Vector2(4f, 2.2f));
            EditorUtility.SetDirty(broken);

            var hdr = AssetDatabase.LoadAssetAtPath<Texture2D>($"{TexDir}/sky.hdr");
            var skyShader = hdr != null ? Shader.Find("Skybox/Panoramic") : Shader.Find("Skybox/Procedural");
            var sky = LoadOrCreate($"{MatDir}/sky.mat", skyShader);
            if (hdr != null) { sky.SetTexture("_MainTex", hdr); sky.SetFloat("_Exposure", 1.1f); }
            EditorUtility.SetDirty(sky);
            AssetDatabase.SaveAssets();
        }

        static Texture2D MissingTextureChecker()
        {
            string path = $"{MatDir}/missing_texture.png";
            var existing = AssetDatabase.LoadAssetAtPath<Texture2D>(path);
            if (existing != null) return existing;
            var tex = new Texture2D(64, 64, TextureFormat.RGB24, false);
            for (int y = 0; y < 64; y++)
                for (int x = 0; x < 64; x++)
                    tex.SetPixel(x, y, ((x / 16) + (y / 16)) % 2 == 0 ? new Color(1f, 0f, 1f) : Color.black);
            File.WriteAllBytes(path, tex.EncodeToPNG());
            Object.DestroyImmediate(tex);
            AssetDatabase.ImportAsset(path);
            var importer = (TextureImporter)AssetImporter.GetAtPath(path);
            importer.filterMode = FilterMode.Point;
            importer.wrapMode = TextureWrapMode.Repeat;
            importer.SaveAndReimport();
            return AssetDatabase.LoadAssetAtPath<Texture2D>(path);
        }

        static Material LoadOrCreate(string path, Shader shader)
        {
            var m = AssetDatabase.LoadAssetAtPath<Material>(path);
            if (m == null)
            {
                m = new Material(shader);
                AssetDatabase.CreateAsset(m, path);
            }
            else if (m.shader != shader) m.shader = shader;
            return m;
        }

        static Color FallbackColor(string slot) => CityBuilder.Fallback.TryGetValue(slot, out var c) ? c : Color.gray;

        [MenuItem("Playtester 3D/Build Windows")]
        public static void BuildWindows()
        {
            bool ok = Build();
            if (ok) EditorUtility.RevealInFinder(BuildPath);
            else EditorUtility.DisplayDialog("Glitch City", "The build failed: see the Console for the first red error.", "OK");
        }

        /// <summary>For batch mode: Unity.exe -batchmode -quit -projectPath unity3d -executeMethod GlitchCity.EditorTools.CitySetup.BuildWindowsBatch</summary>
        public static void BuildWindowsBatch()
        {
            if (!Build()) EditorApplication.Exit(1);
        }

        static bool Build()
        {
            EnsureMaterials();
            EnsureScene();
            PlayerSettings.productName = "Glitch City";
            PlayerSettings.runInBackground = true;          // keeps running while the agent's terminal has focus
            PlayerSettings.visibleInBackground = true;
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.defaultScreenWidth = 1280;
            PlayerSettings.defaultScreenHeight = 720;
            PlayerSettings.resizableWindow = true;
            var report = BuildPipeline.BuildPlayer(new BuildPlayerOptions
            {
                scenes = new[] { ScenePath },
                locationPathName = BuildPath,
                target = BuildTarget.StandaloneWindows64,
                options = BuildOptions.None,
            });
            bool ok = report.summary.result == BuildResult.Succeeded;
            Debug.Log($"[Glitch City] build {report.summary.result}: {BuildPath} ({report.summary.totalSize / 1048576UL} MB)");
            return ok;
        }
    }

    /// <summary>Import settings for the fetched CC0 textures: normal maps as normal maps, 1K max, HDR sky as-is.</summary>
    public sealed class CityTextureImport : AssetPostprocessor
    {
        void OnPreprocessTexture()
        {
            if (!assetPath.StartsWith(CitySetup.TexDir + "/")) return;
            var ti = (TextureImporter)assetImporter;
            if (assetPath.EndsWith(".hdr"))
            {
                ti.maxTextureSize = 2048;
                ti.mipmapEnabled = false;
                return;
            }
            ti.maxTextureSize = 1024;
            ti.anisoLevel = 4;
            if (assetPath.Contains("_nor")) ti.textureType = TextureImporterType.NormalMap;
        }

        static void OnPostprocessAllAssets(string[] imported, string[] deleted, string[] moved, string[] movedFrom)
        {
            if (imported.Any(p => p.StartsWith(CitySetup.TexDir + "/") && !p.EndsWith(".txt")))
                EditorApplication.delayCall += CitySetup.EnsureMaterials;
        }
    }
}
