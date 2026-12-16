using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Linq;
using AiPlaytester;
using UnityEngine;
using UnityEngine.AI;
using UnityEngine.SceneManagement;
using Debug = UnityEngine.Debug;

namespace GlitchCity
{
    /// <summary>
    /// Glitch City: the 3D test game. A small town with 12 switchable seeded bugs (ids match
    /// playtester/eval/ground_truth3d.py), playable by a human and drivable by the AI Playtester through the SDK.
    /// Starts by itself in any scene named "City"; launch flags: -bugs 1,4,9, -level 2 (the held-out map) and -playtester-port 7777.
    /// </summary>
    public sealed class CityGame : MonoBehaviour, IPlaytesterGame
    {
        static readonly string[] ActionNames =
            { "noop", "forward", "back", "left", "right", "turn_left", "turn_right", "jump", "forward_jump", "sprint", "interact", "pause" };

        public static CityGame Instance { get; private set; }

        [NonSerialized] public CityLayout layout;
        CityObjects city;
        public PlayerController3D player;
        readonly HashSet<int> bugs = new HashSet<int>();
        readonly VendingMachine vending = new VendingMachine();
        NavMeshDataInstance navMesh;

        // game state
        public int coins, deaths;
        public bool hasKey, coinTaken, keyTaken, doorOpen, paused, inputLocked;
        public string zone = "street";
        string lastAction = "noop";

        // the action the agent holds for the current step
        Vector2 heldMove;
        bool heldSprint, heldJump;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Boot()
        {
            if (SceneManager.GetActiveScene().name != "City" || Instance != null) return;
            new GameObject("Glitch City").AddComponent<CityGame>();
        }

        void Awake()
        {
            Instance = this;
            int level = PlaytesterArgs.GetInt("-level", 1);
#if UNITY_EDITOR
            if (int.TryParse(Environment.GetEnvironmentVariable("PLAYTESTER_LEVEL"), out int editorLevel)) level = editorLevel;
#endif
            layout = CityLayout.Load(level);
            foreach (int id in PlaytesterArgs.GetInts("-bugs")) bugs.Add(id);
#if UNITY_EDITOR
            foreach (var part in (Environment.GetEnvironmentVariable("PLAYTESTER_BUGS") ?? "").Split(','))
                if (int.TryParse(part.Trim(), out int id)) bugs.Add(id);
#endif
            city = CityBuilder.Build(layout);
            player = PlayerController3D.Create(layout, city.root);

            var cam = Camera.main;
            if (cam == null)
            {
                cam = new GameObject("Main Camera") { tag = "MainCamera" }.AddComponent<Camera>();
                cam.gameObject.AddComponent<AudioListener>();
            }
            cam.fieldOfView = 60f;
            cam.nearClipPlane = 0.1f;
            cam.farClipPlane = 400f;
            var urp = UnityEngine.Rendering.Universal.CameraExtensions.GetUniversalAdditionalCameraData(cam);
            urp.renderPostProcessing = true;
            urp.antialiasing = UnityEngine.Rendering.Universal.AntialiasingMode.FastApproximateAntialiasing;
            cam.gameObject.AddComponent<ThirdPersonCamera>().target = player;
            gameObject.AddComponent<CityHud>().game = this;

            ApplyBugs();
            ResetGame(null, 0);
            PlaytesterHost.Attach(this);
            if (bugs.Count > 0) Debug.Log("[Glitch City] seeded bugs on: " + string.Join(",", bugs.OrderBy(b => b)));
        }

        // ------------------------------------------------------------------ bugs
        public bool Bug(int id) => bugs.Contains(id);

        void ApplyBugs()
        {
            city.holeFloor.enabled = !Bug(1);                     // 1: the alley patch has no collider
            if (city.fence != null) city.fence.SetActive(Bug(2)); // 2: an invisible wall in the park
            city.marketCollider.enabled = !Bug(3);                // 3: the market hall has no colliders
            city.billboardPanel.sharedMaterial = CityBuilder.Mat(Bug(9) ? "billboard_broken" : "billboard");  // 9: missing shader
            vending.forgetToRestock = Bug(7);                     // 7: see VendingMachine.Dispense
            BuildNavMesh();
        }

        void BuildNavMesh()
        {
            if (navMesh.valid) navMesh.Remove();
            var bounds = new Bounds(Vector3.zero, new Vector3(layout.size.x + 10, 40, layout.size.y + 10));
            var sources = new List<NavMeshBuildSource>();
            NavMeshBuilder.CollectSources(bounds, ~(1 << CityBuilder.PlayerLayer), NavMeshCollectGeometry.PhysicsColliders, 0,
                                          new List<NavMeshBuildMarkup>(), sources);
            var data = NavMeshBuilder.BuildNavMeshData(NavMesh.GetSettingsByID(0), sources, bounds, Vector3.zero, Quaternion.identity);
            navMesh = NavMesh.AddNavMeshData(data);
        }

        // ------------------------------------------------------------------ simulation (one frame)
        void Update()
        {
            float dt = Time.deltaTime;
            if (!PlaytesterHost.AgentConnected)
            {
                if (HumanInput.Pause) TogglePause();
                if (HumanInput.Interact) Interact();
                if (!paused && HumanInput.Click) Cursor.lockState = CursorLockMode.Locked;
                if (!paused && !inputLocked) player.yaw = (player.yaw + HumanInput.TurnDegrees(dt)) % 360f;
                heldMove = HumanInput.Move();
                heldSprint = HumanInput.Sprint && heldMove.y > 0;
                heldJump = HumanInput.Jump;
                lastAction = heldSprint ? "sprint" : heldMove != Vector2.zero ? "forward" : "noop";
            }
            Tick(dt);
        }

        void Tick(float dt)
        {
            if (dt <= 0f || paused) return;   // lockstep frames between agent requests have dt = 0
            Vector3 p = player.transform.position;
            bool corner = Bug(4) && ZoneRect(BugZone(4)).ContainsStrict(p.x, p.z);   // 4: the corner's colliders hold the player
            player.Simulate(dt, inputLocked ? Vector2.zero : heldMove, heldSprint, heldJump && !inputLocked, corner);
            p = player.transform.position;
            zone = ZoneAt(p);

            var crate = layout.boxes.First(b => b.kind == "crate");
            if (Bug(5) && crate.rect.ContainsStrict(p.x, p.z, layout.radius + 0.15f))   // 5: overlapping colliders launch the player
            {
                player.velocity = new Vector3(30f, 45f, 0f);
                player.grounded = false;
                PlaytesterHost.Emit("physics_impulse", ("speed", 54.1f));
            }
            if (!coinTaken && Vector2.Distance(new Vector2(p.x, p.z), layout.coin) < 1f)
            {
                coinTaken = true;
                city.coin.SetActive(false);
                bool counted = !Bug(12);                          // 12: the pickup does not reach the counter
                if (counted) coins++;
                PlaytesterHost.Emit("coin_collected", ("counted", counted), ("coins", coins));
            }
            if (!keyTaken && Vector2.Distance(new Vector2(p.x, p.z), layout.key) < 1f)
            {
                keyTaken = hasKey = true;
                city.key.SetActive(false);
                PlaytesterHost.Emit("key_collected");
            }
            bool drowned = layout.canal.Contains(p.x, p.z) && p.y <= 0.1f;
            if (p.y < layout.killY || drowned)
            {
                deaths++;
                PlaytesterHost.Emit("death", ("cause", drowned ? "drowned" : "fell"));
                var at = Bug(11) ? layout.badRespawn : layout.spawn.position;   // 11: the respawn point sits under the map
                player.Teleport(at, player.yaw);
            }
            if (Bug(8) && zone == BugZone(8)) BusyWait(55);              // 8: an expensive effect in the market
        }

        static void BusyWait(int ms)
        {
            var sw = Stopwatch.StartNew();
            while (sw.ElapsedMilliseconds < ms) { }
        }

        void TogglePause()
        {
            if (!paused && lastAction == "sprint" && Bug(6)) inputLocked = true;   // 6: pausing mid-sprint locks input
            paused = !paused;
            Cursor.lockState = paused ? CursorLockMode.None : Cursor.lockState;
            PlaytesterHost.Emit("pause_toggled", ("paused", paused));
        }

        public string NearbyUse()
        {
            Vector3 p = player.transform.position;
            if (Vector2.Distance(new Vector2(p.x, p.z), new Vector2(layout.vendingUse.x, layout.vendingUse.y)) < layout.vendingUse.z)
                return "Use vending machine";
            if (!doorOpen && Vector2.Distance(new Vector2(p.x, p.z), new Vector2(layout.doorUse.x, layout.doorUse.y)) < layout.doorUse.z)
                return hasKey ? "Open garage door" : "Garage door (locked)";
            return null;
        }

        void Interact()
        {
            Vector3 p = player.transform.position;
            var xz = new Vector2(p.x, p.z);
            if (Vector2.Distance(xz, new Vector2(layout.vendingUse.x, layout.vendingUse.y)) < layout.vendingUse.z)
            {
                string item = vending.Dispense();
                PlaytesterHost.Emit("item_dispensed", ("item", item));
            }
            if (!doorOpen && Vector2.Distance(xz, new Vector2(layout.doorUse.x, layout.doorUse.y)) < layout.doorUse.z
                && (hasKey || Bug(10)))                                  // 10: the lock check is skipped
            {
                doorOpen = true;
                city.door.SetActive(false);
                PlaytesterHost.Emit("door_opened", ("had_key", hasKey));
            }
        }

        // ------------------------------------------------------------------ queries
        string BugZone(int id) => layout.bugZones.TryGetValue(id, out var z) ? z : "";
        GroundRect ZoneRect(string name) => layout.zones.First(z => z.Key == name).Value;

        string ZoneAt(Vector3 p)
        {
            foreach (var z in layout.zones)
                if (z.Value.Contains(p.x, p.z)) return z.Key;
            return "street";
        }

        bool InsideGeometry(Vector3 p)
        {
            foreach (var kv in city.solids)
            {
                var b = kv.Key;
                if (b.kind == "collider_only" || !kv.Value.activeInHierarchy) continue;
                if (b.rect.ContainsStrict(p.x, p.z) && p.y < b.h - 0.1f && p.y > -0.5f) return true;
            }
            return false;
        }

        // ------------------------------------------------------------------ IPlaytesterGame
        public string GameName => layout.level <= 1 ? "glitch-city" : "glitch-city-map" + layout.level;
        public IList<string> Actions => ActionNames;
        public IList<string> Teleports => layout.teleports.Select(t => t.name).ToList();
        public IList<string> Zones => layout.zones.Select(z => z.Key).ToList();
        public IList<int> BugIds => layout.bugNames.Keys.OrderBy(k => k).ToList();

        public void SetBugs(IList<int> ids)
        {
            bugs.Clear();
            foreach (int id in ids) bugs.Add(id);
            ApplyBugs();
        }

        public void ResetGame(string checkpoint, int seed)
        {
            var tp = layout.teleports.Find(t => t.name == checkpoint) ?? layout.spawn;
            coins = deaths = 0;
            hasKey = coinTaken = keyTaken = doorOpen = paused = inputLocked = false;
            city.coin.SetActive(true);
            city.key.SetActive(true);
            city.door.SetActive(true);
            vending.Restock();
            lastAction = "noop";
            heldMove = Vector2.zero;
            heldSprint = heldJump = false;
            player.Teleport(tp.position, tp.yaw);
            player.ClearContacts();
            zone = ZoneAt(tp.position);
        }

        public void BeginStep(string action)
        {
            player.ClearContacts();
            heldMove = Vector2.zero;
            heldSprint = heldJump = false;
            string previous = lastAction;
            lastAction = action;
            switch (action)
            {
                case "pause":
                    lastAction = previous;   // the bug-6 check looks at what came before the pause
                    TogglePause();
                    lastAction = action;
                    break;
                case "interact": Interact(); break;
                case "turn_left": if (!paused && !inputLocked) player.yaw = (player.yaw - layout.turn + 360f) % 360f; break;
                case "turn_right": if (!paused && !inputLocked) player.yaw = (player.yaw + layout.turn) % 360f; break;
                case "forward": heldMove = new Vector2(0, 1); break;
                case "back": heldMove = new Vector2(0, -1); break;
                case "left": heldMove = new Vector2(-1, 0); break;
                case "right": heldMove = new Vector2(1, 0); break;
                case "sprint": heldMove = new Vector2(0, 1); heldSprint = true; break;
                case "jump": heldJump = true; break;
                case "forward_jump": heldMove = new Vector2(0, 1); heldJump = true; break;
            }
        }

        public void EndStep() { }

        public void WriteState(IDictionary<string, object> s)
        {
            Vector3 p = player.transform.position;
            Vector3 v = player.velocity;
            s["x"] = Math.Round(p.x, 3);
            s["y"] = Math.Round(p.y, 3);
            s["z"] = Math.Round(p.z, 3);
            s["yaw"] = Math.Round(player.yaw, 1);
            s["vel"] = new List<object> { Math.Round(v.x, 2), Math.Round(player.grounded ? 0 : v.y, 2), Math.Round(v.z, 2) };
            s["grounded"] = player.grounded;
            s["zone"] = ZoneAt(p);
            s["inside_geometry"] = InsideGeometry(p);
            s["bounds"] = new Dictionary<string, object> { ["min"] = layout.boundsMin, ["max"] = layout.boundsMax };
            s["deaths"] = deaths;
            s["crashed"] = false;
            s["paused"] = paused;
            s["coins"] = coins;
            s["has_key"] = hasKey;
            s["door_open"] = doorOpen;
            s["level_complete"] = false;
            s["contacts"] = player.contacts.Select(c => (object)new Dictionary<string, object> { ["name"] = c.Key, ["visible"] = c.Value }).ToList();
        }

        public bool TryGetTeleport(string name, out Vector3 position)
        {
            var tp = layout.teleports.Find(t => t.name == name);
            position = tp?.position ?? Vector3.zero;
            return tp != null;
        }

        public IDictionary<string, object> NavPath(Vector3 target)
        {
            var points = new List<object>();
            bool reachable = false;
            if (NavMesh.SamplePosition(player.transform.position, out var from, 3f, NavMesh.AllAreas) &&
                NavMesh.SamplePosition(target, out var to, 3f, NavMesh.AllAreas))
            {
                var path = new NavMeshPath();
                NavMesh.CalculatePath(from.position, to.position, NavMesh.AllAreas, path);
                reachable = path.status == NavMeshPathStatus.PathComplete;
                foreach (var c in path.corners)
                    points.Add(new List<object> { Math.Round(c.x, 2), Math.Round(c.y, 2), Math.Round(c.z, 2) });
            }
            return new Dictionary<string, object> { ["reachable"] = reachable, ["points"] = points };
        }

        void OnDestroy()
        {
            if (navMesh.valid) navMesh.Remove();
            if (Instance == this) Instance = null;
        }
    }
}
