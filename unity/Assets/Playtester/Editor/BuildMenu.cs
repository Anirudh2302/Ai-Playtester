using System.IO;
using UnityEditor;
using UnityEditor.SceneManagement;
using UnityEngine;

namespace Playtester.EditorTools
{
    /// <summary>One-click builds: menu "Playtester > Build Windows (for the agent)" and "Build WebGL (public demo)".</summary>
    public static class BuildMenu
    {
        const string ScenePath = "Assets/Scenes/Main.unity";

        static string EnsureScene()
        {
            if (!File.Exists(ScenePath))
            {
                Directory.CreateDirectory("Assets/Scenes");
                var scene = EditorSceneManager.NewScene(NewSceneSetup.DefaultGameObjects, NewSceneMode.Single);
                EditorSceneManager.SaveScene(scene, ScenePath);
            }
            return ScenePath;
        }

        static void Configure()
        {
            PlayerSettings.productName = "GlitchGarden";
            PlayerSettings.runInBackground = true;
            PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
            PlayerSettings.defaultScreenWidth = 1320;
            PlayerSettings.defaultScreenHeight = 440;
            PlayerSettings.resizableWindow = true;
            // Gzip with a JS fallback works on any static host (Vercel) without special headers.
            PlayerSettings.WebGL.compressionFormat = WebGLCompressionFormat.Gzip;
            PlayerSettings.WebGL.decompressionFallback = true;
            // ML-Agents -> Inference Engine -> App UI ships a WebGL library built with embind; link it.
#pragma warning disable 618
            if (!PlayerSettings.WebGL.emscriptenArgs.Contains("-lembind"))
                PlayerSettings.WebGL.emscriptenArgs = (PlayerSettings.WebGL.emscriptenArgs + " -lembind").Trim();
#pragma warning restore 618
            // Strip unused package code (App UI's TextMate bindings) so its embind library is never linked.
            PlayerSettings.SetManagedStrippingLevel(UnityEditor.Build.NamedBuildTarget.WebGL, ManagedStrippingLevel.High);
        }

        static void Build(BuildTarget target, string path)
        {
            if (EditorApplication.isPlaying)
            {
                EditorUtility.DisplayDialog("Stop Play mode first",
                    "Press the Play button at the top to stop the game, then choose this menu again.", "OK");
                return;
            }
            if (!EditorSceneManager.SaveCurrentModifiedScenesIfUserWantsTo()) return;
            Configure();
            var options = new BuildPlayerOptions
            {
                scenes = new[] { EnsureScene() },
                locationPathName = path,
                target = target,
                options = BuildOptions.None,
            };
            var report = BuildPipeline.BuildPlayer(options);
            var ok = report.summary.result == UnityEditor.Build.Reporting.BuildResult.Succeeded;
            Debug.Log(ok ? $"Playtester build OK: {Path.GetFullPath(path)}" : $"Playtester build FAILED: {report.summary.result}");
            if (ok) EditorUtility.RevealInFinder(path);
        }

        [MenuItem("Playtester/Build Windows (for the agent)")]
        static void BuildWindows() => Build(BuildTarget.StandaloneWindows64, "../Builds/Windows/GlitchGarden.exe");

        [MenuItem("Playtester/Build WebGL (public demo)")]
        static void BuildWebGL() => Build(BuildTarget.WebGL, "../web"); // committed and served by Vercel
    }
}
