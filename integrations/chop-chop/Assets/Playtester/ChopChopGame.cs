using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using AiPlaytester;
using Cinemachine;
using UnityEngine;
using UnityEngine.AddressableAssets;
using UnityEngine.InputSystem;
using UnityEngine.InputSystem.LowLevel;
using UnityEngine.Playables;
using UnityEngine.ResourceManagement.AsyncOperations;

/// <summary>
/// Connects Unity's open-source game "Chop Chop" (UnityTechnologies/open-project-1) to the AI Playtester SDK.
/// None of the game's own files are changed. The agent plays through a virtual keyboard, so every action goes through
/// the game's real input map and game states, exactly like a person at a keyboard. The only things done behind the
/// game's back are test-harness jobs: choosing where to start, turning the camera by an exact angle, and reading state.
/// </summary>
public sealed class ChopChopGame : MonoBehaviour, IPlaytesterGame, IPlaytesterLoading
{
	const string LocationAddress = "Assets/ScriptableObjects/SceneData/Locations/{0}.asset";
	const float TurnDegrees = 45f;

	static readonly string[] ActionNames =
	{
		"noop", "forward", "back", "left", "right", "turn_left", "turn_right", "jump", "forward_jump", "sprint",
		"interact", "attack", "pause",
	};

	[Serializable] public class Point { public string name, location, kind; public Vector3 position; public float yaw; }
	[Serializable] public class PointFile { public List<string> locations = new List<string>(); public List<Point> points = new List<Point>(); }

	enum Stage { Boot, CloseMenus, Load, WaitForLocation, SkipIntro, Place, Settle, Done }

	PointFile file = new PointFile();
	Keyboard keyboard;
	SceneLoader loader;
	Protagonist player;
	CharacterController body;
	ContactProbe contacts;
	Bounds bounds;
	string boundsFor;
	int deaths;
	bool wasDead, wasPaused;
	string lastZone;
	float turnTarget;
	Vector3 lastPosition;
	bool turning;

	Stage stage = Stage.Boot;
	int stageFrames;
	Point startPoint;
	string startLocation;
	AsyncOperationHandle<LocationSO> locationHandle;
	bool unloading;

	[RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
	static void Boot()
	{
		// Only when the playtester launched this build: without the flag the game is untouched.
		if (PlaytesterArgs.GetInt("-playtester-port", -1) < 0) return;
		var go = new GameObject("Chop Chop Playtester Adapter");
		DontDestroyOnLoad(go);
		var game = go.AddComponent<ChopChopGame>();
		var json = Resources.Load<TextAsset>("playtester_points");
		if (json != null) game.file = JsonUtility.FromJson<PointFile>(json.text);
		game.keyboard = InputSystem.AddDevice<Keyboard>("PlaytesterKeyboard");
		PlaytesterHost.Attach(game);
	}

	// ------------------------------------------------------------------ what the game offers
	public string GameName => "chop-chop";
	public IList<string> Actions => ActionNames;
	public IList<string> Teleports => file.points.Select(p => p.name).ToList();
	public IList<string> Zones => file.locations;
	public IList<int> BugIds => new List<int>();      // a real game: nothing is planted
	public void SetBugs(IList<int> ids) { }

	// ------------------------------------------------------------------ reset
	public void ResetGame(string checkpoint, int seed)
	{
		startPoint = checkpoint == null ? null : file.points.Find(p => p.name == checkpoint);
		if (checkpoint != null && startPoint == null) throw new ArgumentException($"unknown start point '{checkpoint}'");
		startLocation = startPoint != null ? startPoint.location : "Beach";    // the game's own first location
		UnityEngine.Random.InitState(seed);
		deaths = 0;
		wasDead = wasPaused = turning = unloading = false;
		Hold();
		Go(Stage.Boot);
	}

	void Go(Stage next) { stage = next; stageFrames = 0; }

	public bool ContinueReset()
	{
		stageFrames++;
		if (loader == null) loader = FindObjectOfType<SceneLoader>();
		switch (stage)
		{
			case Stage.Boot:    // the main menu has to be up before a location can load
				if (loader != null && !LoaderBusy && Get<GameSceneSO>(loader, "_currentlyLoadedScene") != null) Go(Stage.CloseMenus);
				break;

			case Stage.CloseMenus:    // leave a pause menu or a dialogue the way a player would, so the UI is not left half open
				var state = State;
				if (FindPlayer() == null || state == null || Playable(state.CurrentGameState) || stageFrames > 300) { Hold(); Go(Stage.Load); }
				else Tap(state.CurrentGameState == GameState.Pause || state.CurrentGameState == GameState.Inventory ? Key.Escape : Key.Space);
				break;

			case Stage.Load:
				if (stageFrames == 1)
					locationHandle = Addressables.LoadAssetAsync<LocationSO>(string.Format(LocationAddress, startLocation));
				if (!locationHandle.IsDone || LoaderBusy) break;
				if (locationHandle.Status != AsyncOperationStatus.Succeeded)
					throw new InvalidOperationException($"could not load location '{startLocation}'");
				// The game only ever moves on to another location: its loader cannot reload the open one, because it asks
				// for the scene before the old copy is gone. So close that copy first and wait until it is.
				if (Zone == startLocation && locationHandle.Result.sceneReference.OperationHandle.IsValid())
				{
					if (!unloading) { unloading = true; locationHandle.Result.sceneReference.UnLoadScene(); }
					break;
				}
				var save = FindSaveSystem();
				if (save != null) save.SetNewGameData();     // empty bag, quests at the start: what "New Game" does
				var spawner = FindObjectOfType<SpawnSystem>();
				var path = spawner != null ? Get<PathStorageSO>(spawner, "_pathTaken") : null;
				if (path != null) path.lastPathTaken = null;
				player = null;
				Get<LoadEventChannelSO>(loader, "_loadLocation").RaiseEvent(locationHandle.Result, false, true);
				Go(Stage.WaitForLocation);
				break;

			case Stage.WaitForLocation:
				if (!LoaderBusy && Zone == startLocation && FindPlayer() != null && stageFrames > 5) Go(Stage.SkipIntro);
				break;

			case Stage.SkipIntro:
				if (stageFrames > 20 && !InCutscene && (State == null || Playable(State.CurrentGameState))) { Hold(); Go(Stage.Place); }
				else if (InCutscene || (State != null && !Playable(State.CurrentGameState))) Tap(Key.Space);
				break;

			case Stage.Place:
				Watch();    // the reload made a new player: let go of the old one's components
				var damageable = player.GetComponent<Damageable>();
				if (damageable != null) damageable.Revive();
				if (startPoint != null) Teleport(startPoint.position, startPoint.yaw);
				Go(Stage.Settle);
				break;

			case Stage.Settle:
				if (stageFrames == 5 && startPoint != null) { turnTarget = startPoint.yaw; turning = true; }
				if (stageFrames >= 45)
				{
					Watch();
					lastZone = Zone;
					contacts.Clear();
					Go(Stage.Done);
				}
				break;
		}
		return stage == Stage.Done;
	}

	void Teleport(Vector3 position, float yaw)
	{
		body.enabled = false;    // a CharacterController overrides transform changes while it is enabled
		player.transform.SetPositionAndRotation(position, Quaternion.Euler(0f, yaw, 0f));
		body.enabled = true;
		Physics.SyncTransforms();
		var cameras = FindObjectOfType<CameraManager>();
		if (cameras != null) cameras.SetupProtagonistVirtualCamera();
	}

	// ------------------------------------------------------------------ playing
	public bool IsLoading => LoaderBusy || (FindPlayer() == null && Zone != "MainMenu");

	public void BeginStep(string action)
	{
		Watch();
		if (contacts != null) contacts.Clear();
		switch (action)
		{
			case "forward": Hold(Key.W); break;
			case "back": Hold(Key.S); break;
			case "left": Hold(Key.A); break;
			case "right": Hold(Key.D); break;
			case "sprint": Hold(Key.W, Key.LeftShift); break;
			case "jump": Press(Key.Space); break;
			case "forward_jump": Press(Key.Space, Key.W); break;
			case "interact": Press(Key.E); break;
			case "attack": Press(Key.F); break;
			case "pause": Press(Key.Escape); break;
			case "turn_left": Hold(); Turn(-TurnDegrees); break;
			case "turn_right": Hold(); Turn(TurnDegrees); break;
			default: Hold(); break;
		}
	}

	public void EndStep()
	{
		Watch();
		if (Zone != lastZone)
		{
			PlaytesterHost.Emit("location_changed", ("from", lastZone), ("to", Zone));
			lastZone = Zone;
		}
		bool paused = State != null && State.CurrentGameState == GameState.Pause;
		if (paused != wasPaused) PlaytesterHost.Emit("pause_toggled", ("paused", paused));
		wasPaused = paused;
	}

	void Turn(float degrees)
	{
		if (Camera.main == null) return;
		turnTarget = Mathf.Repeat((turning ? turnTarget : Camera.main.transform.eulerAngles.y) + degrees, 360f);
		turning = true;
	}

	void Update()
	{
		if (Time.timeScale == 0f) return;
		if (player != null)
		{
			var d = player.GetComponent<Damageable>();
			bool dead = d != null && d.IsDead;
			if (dead && !wasDead && stage == Stage.Done) { deaths++; PlaytesterHost.Emit("death"); }
			wasDead = dead;
		}
		if (!turning || Camera.main == null) return;
		var cameras = FindObjectOfType<CameraManager>();
		if (cameras == null) return;
		float left = Mathf.DeltaAngle(Camera.main.transform.eulerAngles.y, turnTarget);
		if (Mathf.Abs(left) < 2f) { turning = false; return; }
		cameras.freeLookVCam.m_XAxis.Value += Mathf.Clamp(left, -25f, 25f);
	}

	// ------------------------------------------------------------------ keyboard
	void Hold(params Key[] keys) => InputSystem.QueueStateEvent(keyboard, new KeyboardState(keys));

	/// <summary>A fresh key press, even when the same key was down during the previous step.</summary>
	void Press(Key key, params Key[] held)
	{
		Hold(held);
		Hold(held.Concat(new[] { key }).ToArray());
	}

	void Tap(Key key)
	{
		if (stageFrames % 12 == 0) Hold(key);
		else if (stageFrames % 12 == 6) Hold();
	}

	// ------------------------------------------------------------------ state
	public void WriteState(IDictionary<string, object> s)
	{
		Watch();
		s["zone"] = Zone ?? "loading";
		var mode = State != null ? State.CurrentGameState : GameState.Gameplay;
		s["mode"] = mode.ToString();
		s["paused"] = !Playable(mode) || InCutscene;    // walking is not expected to work in menus and dialogues
		s["deaths"] = deaths;
		var health = player != null ? player.GetComponent<Damageable>() : null;
		s["dead"] = health != null && health.IsDead;
		s["crashed"] = false;
		if (player == null)    // the agent walked the pause menu back to the main menu: no player exists there
		{
			s["x"] = lastPosition.x; s["y"] = lastPosition.y; s["z"] = lastPosition.z;
			s["yaw"] = 0f; s["grounded"] = true; s["paused"] = true;
			return;
		}
		Vector3 p = player.transform.position, v = body.velocity;
		lastPosition = p;
		s["x"] = Math.Round(p.x, 3);
		s["y"] = Math.Round(p.y, 3);
		s["z"] = Math.Round(p.z, 3);
		s["yaw"] = Math.Round(Camera.main != null ? Camera.main.transform.eulerAngles.y : player.transform.eulerAngles.y, 1);
		bool grounded = Grounded(p);
		s["grounded"] = grounded;
		s["vel"] = new List<object> { Math.Round(v.x, 2), Math.Round(grounded ? 0 : v.y, 2), Math.Round(v.z, 2) };
		s["inside_geometry"] = InsideGeometry(p);
		var b = LocationBounds();
		s["bounds"] = new Dictionary<string, object> { ["min"] = b.min, ["max"] = b.max };
		s["contacts"] = contacts.Hits.Select(h => (object)new Dictionary<string, object> { ["name"] = h.Key, ["visible"] = h.Value }).ToList();
	}

	bool Grounded(Vector3 p) => body.isGrounded || Physics.SphereCast(p + Vector3.up * (body.radius + 0.1f), body.radius * 0.9f,
		Vector3.down, out _, 0.35f, ~0, QueryTriggerInteraction.Ignore);

	/// <summary>A capsule much thinner than the player overlaps something solid: the player is inside it, not beside it.</summary>
	bool InsideGeometry(Vector3 p)
	{
		Vector3 centre = p + body.center;
		float r = body.radius * 0.4f, half = Mathf.Max(0f, body.height * 0.5f - body.radius);
		var found = Physics.OverlapCapsule(centre - Vector3.up * half * 0.5f, centre + Vector3.up * half * 0.5f, r, ~0, QueryTriggerInteraction.Ignore);
		return found.Any(c => !c.transform.IsChildOf(player.transform) && c.attachedRigidbody == null
			&& c.GetComponentInParent<Damageable>() == null && c.GetComponentInParent<NPC>() == null);
	}

	/// <summary>The space the location's solid colliders take up, with a margin; leaving it means leaving the world.</summary>
	Bounds LocationBounds()
	{
		if (boundsFor == Zone && boundsFor != null) return bounds;
		var solid = FindObjectsOfType<Collider>().Where(c => !c.isTrigger && c.enabled && !c.transform.IsChildOf(player.transform)).ToList();
		bounds = solid.Count > 0 ? solid[0].bounds : new Bounds(player.transform.position, Vector3.one * 1000f);
		foreach (var c in solid) bounds.Encapsulate(c.bounds);
		bounds.Expand(20f);
		boundsFor = Zone;
		return bounds;
	}

	public bool TryGetTeleport(string name, out Vector3 position)
	{
		var point = file.points.Find(p => p.name == name);
		position = point != null ? point.position : Vector3.zero;
		return point != null;
	}

	/// <summary>Most of the game's locations have no baked navmesh, so no path is ever promised.</summary>
	public IDictionary<string, object> NavPath(Vector3 target) =>
		new Dictionary<string, object> { ["reachable"] = false, ["points"] = new List<object>() };

	// ------------------------------------------------------------------ finding the game's objects
	bool LoaderBusy => loader == null || Get<bool>(loader, "_isLoading");
	string Zone { get { var scene = loader != null ? Get<GameSceneSO>(loader, "_currentlyLoadedScene") : null; return scene != null ? scene.name : null; } }
	static bool Playable(GameState s) => s == GameState.Gameplay || s == GameState.Combat;

	GameStateSO State
	{
		get
		{
			var ui = FindObjectOfType<UIManager>();
			return ui != null ? Get<GameStateSO>(ui, "_gameStateManager") : null;
		}
	}

	/// <summary>The intro on the beach plays its timeline directly, without telling the game-state manager.</summary>
	bool InCutscene => FindObjectsOfType<CutsceneTrigger>().Any(t =>
	{
		var director = t.GetComponent<PlayableDirector>();
		return director != null && director.state == PlayState.Playing;
	});

	static SaveSystem FindSaveSystem()
	{
		var manager = FindObjectOfType<GameManager>();
		if (manager != null) return Get<SaveSystem>(Get<QuestManagerSO>(manager, "_questManager"), "saveSystem");
		var menu = FindObjectOfType<StartGame>();
		return menu != null ? Get<SaveSystem>(menu, "_saveSystem") : null;
	}

	Protagonist FindPlayer() => player != null ? player : player = FindObjectOfType<Protagonist>();

	/// <summary>The game makes a new player object in every location: find it again and listen to what it touches.</summary>
	void Watch()
	{
		if (FindPlayer() == null) return;
		if (body == null) body = player.GetComponent<CharacterController>();
		if (contacts == null) contacts = player.gameObject.AddComponent<ContactProbe>();
	}

	static T Get<T>(object target, string field)
	{
		var info = target.GetType().GetField(field, BindingFlags.Instance | BindingFlags.NonPublic | BindingFlags.Public);
		if (info == null) throw new MissingFieldException(target.GetType().Name, field);
		return (T)info.GetValue(target);
	}

	/// <summary>Records what the player's CharacterController pushed against, and whether anything is drawn there.</summary>
	sealed class ContactProbe : MonoBehaviour
	{
		public readonly Dictionary<string, bool> Hits = new Dictionary<string, bool>();
		public void Clear() => Hits.Clear();

		void OnControllerColliderHit(ControllerColliderHit hit)
		{
			if (hit.normal.y > 0.5f || hit.collider.isTrigger) return;     // floors and walkable slopes
			string key = hit.collider.name;
			if (Hits.TryGetValue(key, out bool seen) && seen) return;
			Hits[key] = Drawn(hit.collider, hit.point);
		}

		/// <summary>Colliders and visuals are often separate objects, so any drawn renderer around the touched point counts.</summary>
		bool Drawn(Collider c, Vector3 point)
		{
			if (c is TerrainCollider) return true;
			foreach (var r in FindObjectsOfType<Renderer>())
			{
				if (!r.enabled || r is ParticleSystemRenderer || r.transform.IsChildOf(transform)) continue;
				if (r.bounds.SqrDistance(point) < 0.09f) return true;
			}
			return FindObjectsOfType<Terrain>().Any(t => point.y - (t.SampleHeight(point) + t.transform.position.y) < 0.3f);
		}
	}
}
