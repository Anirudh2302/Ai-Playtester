using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using UnityEditor;
using UnityEditor.AddressableAssets.Settings;
using UnityEditor.Build.Reporting;
using UnityEditor.SceneManagement;
using UnityEngine;

/// <summary>
/// Command-line build of Chop Chop with the playtester adapter:
///   Unity.exe -quit -projectPath UOP1_Project -executeMethod ChopChopBuild.Build -logFile build.log
/// It first scans every location for start points (entrances, characters, items, cooking pots, critters), so nobody
/// has to place them by hand.
/// </summary>
public static class ChopChopBuild
{
	const string PointsPath = "Assets/Playtester/Resources/playtester_points.json";
	const string LocationsFolder = "Assets/Scenes/Locations";
	const int PerLocation = 6;

	[MenuItem("AI Playtester/Build Windows")]
	public static void Build()
	{
		ScanLocations();
		// The game is set to IL2CPP, which needs an extra Unity module; Mono ships with the editor.
		PlayerSettings.SetScriptingBackend(BuildTargetGroup.Standalone, ScriptingImplementation.Mono2x);
		// The project still points at its makers' Unity services: our test runs must not send them errors or statistics.
		UnityEditor.CrashReporting.CrashReportingSettings.enabled = false;
		UnityEditor.Analytics.AnalyticsSettings.enabled = false;
		AddressableAssetSettings.BuildPlayerContent();
		string exe = "Builds/Windows/ChopChop.exe";
		Directory.CreateDirectory(Path.GetDirectoryName(exe));
		PlayerSettings.fullScreenMode = FullScreenMode.Windowed;
		PlayerSettings.defaultScreenWidth = 1280;
		PlayerSettings.defaultScreenHeight = 720;
		var report = BuildPipeline.BuildPlayer(EditorBuildSettings.scenes, exe, BuildTarget.StandaloneWindows64, BuildOptions.None);
		Debug.Log($"[ChopChopBuild] {report.summary.result}, {report.summary.totalErrors} errors, {exe}");
		if (report.summary.result != BuildResult.Succeeded) throw new Exception("build failed");
	}

	[MenuItem("AI Playtester/Scan locations")]
	public static void ScanLocations()
	{
		var file = new ChopChopGame.PointFile();
		var body = AssetDatabase.LoadAssetAtPath<GameObject>("Assets/Prefabs/Characters/PigChef.prefab").GetComponentInChildren<CharacterController>(true);
		foreach (var path in Directory.GetFiles(LocationsFolder, "*.unity").Select(p => p.Replace('\\', '/')).OrderBy(p => p))
		{
			string location = Path.GetFileNameWithoutExtension(path);
			if (location.StartsWith("_")) continue;
			EditorSceneManager.OpenScene(path, OpenSceneMode.Single);
			Physics.SyncTransforms();
			if (UnityEngine.Object.FindObjectOfType<SpawnSystem>() == null)    // Beach_Night only plays the ending
			{
				Debug.Log($"[ChopChopBuild] {location}: skipped, the game spawns no player here");
				continue;
			}
			file.locations.Add(location);
			var used = new HashSet<string>();
			var points = new List<ChopChopGame.Point>();

			foreach (var entrance in UnityEngine.Object.FindObjectsOfType<LocationEntrance>().OrderBy(e => e.transform.position.x))
				points.Add(Make(used, location, "entrance", entrance.EntrancePath != null ? entrance.EntrancePath.name : entrance.name,
					entrance.transform.position, entrance.transform.eulerAngles.y));

			var candidates = new List<ChopChopGame.Point>();
			foreach (var go in Interesting())
				if (StandNextTo(go.transform.position, body, out var position, out float yaw))
					candidates.Add(new ChopChopGame.Point { kind = go.tag.ToLowerInvariant(), name = go.name, position = position, yaw = yaw });

			// Spread the points out: each new one is the candidate farthest from those already chosen.
			while (points.Count < PerLocation && candidates.Count > 0)
			{
				var next = candidates.OrderByDescending(c => points.Count == 0 ? 0f : points.Min(p => Vector3.Distance(p.position, c.position)))
					.ThenBy(c => c.name).First();
				candidates.Remove(next);
				points.Add(Make(used, location, next.kind, next.name, next.position, next.yaw));
			}
			file.points.AddRange(points);
			Debug.Log($"[ChopChopBuild] {location}: {points.Count} start points");
		}
		Directory.CreateDirectory(Path.GetDirectoryName(PointsPath));
		File.WriteAllText(PointsPath, JsonUtility.ToJson(file, true));
		AssetDatabase.ImportAsset(PointsPath);
		EditorSceneManager.NewScene(NewSceneSetup.EmptyScene);
	}

	static IEnumerable<GameObject> Interesting() =>
		new[] { "NPC", "CookingPot", "Pickable", "Critter" }.SelectMany(GameObject.FindGameObjectsWithTag).Distinct()
			.OrderBy(g => g.name).ThenBy(g => g.transform.position.x).ThenBy(g => g.transform.position.z);

	static ChopChopGame.Point Make(HashSet<string> used, string location, string kind, string what, Vector3 position, float yaw)
	{
		string clean = System.Text.RegularExpressions.Regex.Replace(what, @"\s*\(\d+\)|\(Clone\)", "").Replace('_', ' ').Trim();
		string name = $"{location.Replace('_', ' ')} {kind} {clean}".ToLowerInvariant();
		string unique = name;
		for (int i = 2; !used.Add(unique); i++) unique = $"{name} {i}";
		return new ChopChopGame.Point { name = unique, location = location, kind = kind, position = position, yaw = yaw };
	}

	/// <summary>A free, level spot 2 to 4 m from the target with a clear view of it, facing it.</summary>
	static bool StandNextTo(Vector3 target, CharacterController body, out Vector3 position, out float yaw)
	{
		float radius = body.radius, height = Mathf.Max(body.height, 2f * radius);
		foreach (float distance in new[] { 2.5f, 3.5f, 2f, 4f })
			for (int i = 0; i < 8; i++)
			{
				Vector3 direction = Quaternion.Euler(0f, i * 45f, 0f) * Vector3.forward;
				Vector3 above = target + direction * distance + Vector3.up * 1.5f;
				if (!Physics.Raycast(above, Vector3.down, out var ground, 3f, ~0, QueryTriggerInteraction.Ignore)) continue;
				if (ground.normal.y < 0.8f) continue;
				Vector3 foot = ground.point + Vector3.up * (radius + 0.1f);
				if (Physics.CheckCapsule(foot, ground.point + Vector3.up * (height - radius + 0.1f), radius, ~0, QueryTriggerInteraction.Ignore)) continue;
				Vector3 eye = ground.point + Vector3.up;
				if (Physics.Linecast(eye, target + Vector3.up - (target - ground.point).normalized * 0.8f, ~0, QueryTriggerInteraction.Ignore)) continue;
				position = ground.point + Vector3.up * 0.05f;
				yaw = Quaternion.LookRotation(Vector3.ProjectOnPlane(target - position, Vector3.up)).eulerAngles.y;
				return true;
			}
		position = Vector3.zero;
		yaw = 0f;
		return false;
	}
}
