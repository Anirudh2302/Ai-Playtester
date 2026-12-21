using System;
using System.IO;
using UnityEditor;
using UnityEngine;

/// <summary>
/// Lets a script ask an editor that is already open for a build, for licences that only work when Unity Hub starts the
/// editor. Create the file "playtester_build.request" in the project folder; the outcome is written to
/// "playtester_build.result" ("ok" or the error).
/// </summary>
[InitializeOnLoad]
static class BuildOnRequest
{
	const string Request = "playtester_build.request", Result = "playtester_build.result", Refreshed = "playtester.refreshed";
	static double next;

	static BuildOnRequest()
	{
		if (!Application.isBatchMode) EditorApplication.update += Poll;
	}

	static void Poll()
	{
		if (EditorApplication.timeSinceStartup < next) return;
		next = EditorApplication.timeSinceStartup + 2;
		if (!File.Exists(Request) || EditorApplication.isCompiling || EditorApplication.isUpdating || EditorApplication.isPlaying) return;
		if (!SessionState.GetBool(Refreshed, false))    // pick up changed scripts first; this may reload the editor's code
		{
			SessionState.SetBool(Refreshed, true);
			AssetDatabase.Refresh();
			return;
		}
		SessionState.SetBool(Refreshed, false);
		File.Delete(Request);
		string outcome = "ok";
		try
		{
			if (EditorUtility.scriptCompilationFailed) throw new Exception("scripts do not compile, see the editor log");
			ChopChopBuild.Build();
		}
		catch (Exception e) { outcome = e.ToString(); }
		File.WriteAllText(Result, outcome);
	}
}
