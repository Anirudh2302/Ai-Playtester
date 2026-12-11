using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Creates the whole game at startup, so any empty scene becomes the demo level.
    /// Also owns level resets (used by the agent's reset and checkpoint tools).
    /// </summary>
    public class Bootstrap : MonoBehaviour
    {
        public static Bootstrap I { get; private set; }

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.SubsystemRegistration)]
        static void ResetStatics() { I = null; }
        public LevelBuilder Level { get; private set; }
        public PlayerController2D Player { get; private set; }
        public Camera Cam { get; private set; }
        HUD hud;

        [RuntimeInitializeOnLoadMethod(RuntimeInitializeLoadType.AfterSceneLoad)]
        static void Create()
        {
            if (FindAnyObjectByType<Bootstrap>()) return;
            new GameObject("Playtester").AddComponent<Bootstrap>();
        }

        void Awake()
        {
            I = this;
            Application.targetFrameRate = 60;
            Time.fixedDeltaTime = 1f / 15f; // one agent decision step = one physics step
            Screen.SetResolution(1320, 440, FullScreenMode.Windowed);

            gameObject.AddComponent<GameState>();
            Level = gameObject.AddComponent<LevelBuilder>();
            Level.Build();
            GameState.I.Bounds = new Rect(0, 0, Level.Width, Level.Height);

            Cam = Camera.main;
            if (!Cam) Cam = new GameObject("Main Camera") { tag = "MainCamera" }.AddComponent<Camera>();
            Cam.orthographic = true;
            Cam.orthographicSize = Level.Height / 2f + 0.4f;
            Cam.transform.position = new Vector3(Level.Width / 2f, Level.Height / 2f, -10f);
            Cam.backgroundColor = new Color(0.53f, 0.75f, 0.92f);
            Cam.clearFlags = CameraClearFlags.SolidColor;

            hud = gameObject.AddComponent<HUD>();
            gameObject.AddComponent<FrameCost>();
            hud.Build(Cam);

            var p = new GameObject("Player");
            p.transform.position = Level.Spawn;
            p.transform.localScale = new Vector3(0.8f, 0.9f, 1f);
            Art.Paint(p, Art.Square, new Color(0.86f, 0.2f, 0.24f), 5);
            p.AddComponent<Rigidbody2D>();
            p.AddComponent<BoxCollider2D>().sharedMaterial = new PhysicsMaterial2D { friction = 0f };
            Player = p.AddComponent<PlayerController2D>();
            Player.spawn = Level.Spawn;

#if !UNITY_WEBGL
            AgentFactory.Attach(p, Cam); // the browser demo is for humans: no ML-Agents bridge there
#endif
        }

        /// <summary>Rebuild the level and put the player at the spawn or a named checkpoint.</summary>
        public void ResetLevel(string checkpoint = null)
        {
            GameState.I.ResetState();
            GameState.I.Deaths = 0;
            Level.Build();
            Level.TryTeleport(checkpoint, out var at); // falls back to the spawn point
            Player.spawn = Level.Spawn;
            Player.ResetPlayer(at);
            hud.ResetTimer();
        }

        void LateUpdate()
        {
            // Fit the whole level on screen whatever the window shape.
            Cam.orthographicSize = Mathf.Max(Level.Height / 2f + 0.4f, (Level.Width / 2f + 0.4f) / Cam.aspect);
        }

        void Update()
        {
            // Keyboard play when no agent is driving (agents set this flag through the side channel).
            if (!AgentFactory.ExternalControl) Player.Command(KeyboardInput.Current());
        }
    }
}
