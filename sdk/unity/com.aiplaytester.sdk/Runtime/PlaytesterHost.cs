using System;
using System.Collections;
using System.Collections.Generic;
using System.Linq;
using UnityEngine;

namespace AiPlaytester
{
    /// <summary>
    /// Drop-in host for the playtester protocol v1 (docs/sdk/protocol.md). Call <see cref="Attach"/> once at startup with
    /// your <see cref="IPlaytesterGame"/>. While an agent is connected the game runs in lockstep: time is frozen between
    /// requests, and each "step" runs a fixed number of frames at a fixed game-time rate, so the agent sees the same
    /// game whether the model answers in 50 ms or 5 s.
    ///
    /// The host also records, without any game code: errors and exceptions from the Unity log, the frame rate during
    /// each step, and a JPEG of the screen. Games add events with <see cref="Emit"/>.
    /// </summary>
    public sealed class PlaytesterHost : MonoBehaviour
    {
        public const int ProtocolVersion = 1;
        public const int DefaultPort = 7777;

        public static PlaytesterHost Instance { get; private set; }

        /// <summary>True while an agent is connected: games should ignore player input and let actions drive.</summary>
        public static bool AgentConnected => Instance != null && Instance.server != null && Instance.server.ClientConnected;

        [Tooltip("Size of the frames sent to the agent.")] public int frameWidth = 512, frameHeight = 288;
        [Tooltip("Game time per frame while the agent drives (Time.captureFramerate).")] public int captureFramerate = 30;
        [Tooltip("Frame rate cap while waiting for the agent, to leave the GPU to the model.")] public int idleFrameRate = 15;
        [Range(1, 100)] public int jpegQuality = 75;
        [Tooltip("Seconds of real time a game that implements IPlaytesterLoading may spend loading.")] public float loadTimeout = 50f;

        IPlaytesterGame game;
        PlaytesterServer server;
        bool busy, wasConnected, quitting;
        int stepCount;
        float gameTimeScale = 1f;      // the game's own time scale: many games pause by setting Time.timeScale to 0
        Texture2D small;
        PlaytesterRecorder recorder;   // -playtester-record DIR: full-resolution frames for demo videos
        static readonly object Gate = new object();
        static readonly List<string> Errors = new List<string>();
        static readonly List<Dictionary<string, object>> Events = new List<Dictionary<string, object>>();
        const int MaxQueued = 200;

        // ------------------------------------------------------------------ public API
        /// <summary>
        /// Starts the host if the game was launched with -playtester-port N (in the Editor it always listens, on 7777 by
        /// default, or on the port in the PLAYTESTER_PORT environment variable; set it to "off" to disable).
        /// Returns null when the host is not started.
        /// </summary>
        public static PlaytesterHost Attach(IPlaytesterGame game)
        {
            if (Instance != null) { Instance.game = game; return Instance; }
            int port = PlaytesterArgs.GetInt("-playtester-port", -1);
            if (port < 0 && Application.isEditor)
            {
                var env = Environment.GetEnvironmentVariable("PLAYTESTER_PORT");
                if (string.Equals(env, "off", StringComparison.OrdinalIgnoreCase)) return null;
                port = int.TryParse(env, out int p) ? p : DefaultPort;
            }
            if (port < 0) return null;

            var go = new GameObject("AI Playtester Host");
            DontDestroyOnLoad(go);
            var host = go.AddComponent<PlaytesterHost>();
            host.game = game;
            host.recorder = PlaytesterRecorder.FromArgs();
            try
            {
                host.server = new PlaytesterServer(port);
                Debug.Log($"[AI Playtester] listening on 127.0.0.1:{host.server.Port}");
            }
            catch (Exception e)
            {
                Debug.LogWarning($"[AI Playtester] could not listen on port {port}: {e.Message}");
                Destroy(go);
                return null;
            }
            return host;
        }

        /// <summary>Report a game event to the agent, e.g. Emit("door_opened", ("had_key", false)).</summary>
        public static void Emit(string type, params (string key, object value)[] fields)
        {
            var ev = new Dictionary<string, object> { ["type"] = type };
            foreach (var (k, v) in fields) ev[k] = v;
            lock (Gate)
            {
                if (Events.Count < MaxQueued) Events.Add(ev);
            }
        }

        /// <summary>Report an error the game detected itself (logged errors and exceptions are collected automatically).</summary>
        public static void ReportError(string message)
        {
            lock (Gate)
            {
                if (Errors.Count < MaxQueued) Errors.Add(message);
            }
        }

        // ------------------------------------------------------------------ lifecycle
        void Awake()
        {
            Instance = this;
            Application.runInBackground = true;  // the agent's window is usually not focused
            Application.logMessageReceivedThreaded += OnLog;
        }

        void OnDestroy()
        {
            Application.logMessageReceivedThreaded -= OnLog;
            server?.Dispose();
            server = null;
            if (Instance == this) Instance = null;
            Time.timeScale = 1f;
            Time.captureFramerate = 0;
        }

        static void OnLog(string condition, string stackTrace, LogType type)
        {
            if (type != LogType.Error && type != LogType.Exception && type != LogType.Assert) return;
            if (condition.StartsWith("[AI Playtester]")) return;
            string where = FirstFrame(stackTrace);
            ReportError(string.IsNullOrEmpty(where) ? condition : $"{condition} (at {where})");
        }

        static string FirstFrame(string stackTrace)
        {
            if (string.IsNullOrEmpty(stackTrace)) return "";
            foreach (var raw in stackTrace.Split('\n'))
            {
                var line = raw.Trim();
                if (line.Length == 0 || line.StartsWith("UnityEngine.Debug") || line.StartsWith("AiPlaytester.")) continue;
                if (line.StartsWith("at ")) line = line.Substring(3);
                return line.Length > 160 ? line.Substring(0, 160) : line;
            }
            return "";
        }

        void Update()
        {
            if (server == null) return;
            bool connected = server.ClientConnected;
            if (connected != wasConnected)
            {
                wasConnected = connected;
                SetLockstep(connected);
            }
            if (!busy && server.Requests.TryDequeue(out var req))
                StartCoroutine(Handle(req));
        }

        void SetLockstep(bool on)
        {
            if (on)
            {
                Debug.Log("[AI Playtester] agent connected: lockstep on");
                Time.timeScale = 0f;
                Time.captureFramerate = captureFramerate;
                QualitySettings.vSyncCount = 0;
                Application.targetFrameRate = idleFrameRate;
            }
            else
            {
                Debug.Log("[AI Playtester] agent disconnected: normal play");
                Time.timeScale = 1f;
                Time.captureFramerate = 0;
                Application.targetFrameRate = -1;
            }
        }

        // ------------------------------------------------------------------ request handling
        IEnumerator Handle(PendingRequest req)
        {
            busy = true;
            var reply = new Dictionary<string, object>();
            IDictionary<string, object> msg = null, args = null;
            string cmd = null, parseError = null;
            try
            {
                msg = MiniJson.Parse(req.Line) as IDictionary<string, object>;
                if (msg == null) parseError = "request is not a JSON object";
                else
                {
                    reply["id"] = msg.TryGetValue("id", out var id) ? id : null;
                    cmd = MiniJson.GetString(msg, "cmd");
                    args = MiniJson.GetObject(msg, "args") ?? new Dictionary<string, object>();
                }
            }
            catch (Exception e) { parseError = "bad request: " + e.Message; }

            if (parseError != null) Fail(reply, parseError);
            else
            {
                switch (cmd)
                {
                    case "hello":
                        Run(reply, Hello);
                        break;
                    case "set_bugs":
                        Run(reply, () =>
                        {
                            var ids = (MiniJson.GetList(args, "ids") ?? new List<object>()).Select(v => (int)MiniJson.ToDouble(v)).ToList();
                            game.SetBugs(ids);
                            return new Dictionary<string, object>();
                        });
                        break;
                    case "nav_path":
                        Run(reply, () => NavPath(args));
                        break;
                    case "quit":
                        reply["ok"] = true;
                        reply["result"] = new Dictionary<string, object>();
                        req.CloseAfter = true;
                        quitting = !Application.isEditor;
                        break;
                    case "reset":
                    {
                        string error = Guard(() =>
                        {
                            stepCount = 0;
                            gameTimeScale = 1f;
                            game.ResetGame(MiniJson.GetString(args, "checkpoint"), MiniJson.GetInt(args, "seed"));
                        });
                        if (error != null) { Fail(reply, error); break; }
                        if (game is IPlaytesterLoading loading)
                        {
                            Time.timeScale = 1f;
                            Application.targetFrameRate = -1;
                            double deadline = Time.realtimeSinceStartupAsDouble + loadTimeout;
                            bool ready = false;
                            while (!ready && error == null)
                            {
                                yield return null;
                                error = Guard(() => ready = loading.ContinueReset());
                                if (!ready && error == null && Time.realtimeSinceStartupAsDouble > deadline)
                                    error = $"reset did not finish loading within {loadTimeout:0} s";
                            }
                            gameTimeScale = Time.timeScale;
                            Time.timeScale = 0f;
                            Application.targetFrameRate = idleFrameRate;
                            if (error != null) { Fail(reply, error); break; }
                        }
                        // a few frozen frames (dt = 0) so lighting, probes and cameras settle before the first picture
                        for (int k = 0; k < 3; k++) yield return null;
                        yield return new WaitForEndOfFrame();
                        recorder?.Capture();
                        Run(reply, () => Observation(1000.0 / Math.Max(1, captureFramerate)));
                        break;
                    }
                    case "step":
                    {
                        string action = MiniJson.GetString(args, "action", "noop");
                        int frames = Mathf.Clamp(MiniJson.GetInt(args, "frames", 4), 1, 240);
                        stepCount++;
                        string error = Guard(() => game.BeginStep(action));
                        if (error != null) ReportError(error);   // a game exception is a finding, not a protocol error
                        Time.timeScale = gameTimeScale;
                        Application.targetFrameRate = -1;
                        double prev = 0, total = 0;
                        int intervals = 0;
                        for (int k = 0; k < frames; k++)
                        {
                            yield return null;  // one game frame of 1/captureFramerate seconds
                            double now = Time.realtimeSinceStartupAsDouble;
                            if (k > 0) { total += now - prev; intervals++; }
                            prev = now;
                            if (recorder != null && k < frames - 1)
                            {
                                yield return new WaitForEndOfFrame();   // the same frame, once it is drawn
                                recorder.Capture();
                            }
                        }
                        if (game is IPlaytesterLoading between && between.IsLoading)
                        {
                            double deadline = Time.realtimeSinceStartupAsDouble + loadTimeout;
                            while (between.IsLoading && Time.realtimeSinceStartupAsDouble < deadline) yield return null;
                            if (between.IsLoading) ReportError($"still loading after {loadTimeout:0} s");
                        }
                        yield return new WaitForEndOfFrame();
                        recorder?.Capture();
                        if (intervals == 0) { total = Time.realtimeSinceStartupAsDouble - prev; intervals = 1; }
                        gameTimeScale = Time.timeScale;   // remember a pause the game made itself
                        Time.timeScale = 0f;
                        Application.targetFrameRate = idleFrameRate;
                        error = Guard(() => game.EndStep());
                        if (error != null) ReportError(error);
                        double frameMs = Math.Max(0.1, 1000.0 * total / intervals);
                        Run(reply, () => Observation(frameMs));
                        break;
                    }
                    default:
                        Fail(reply, $"unknown command '{cmd}'");
                        break;
                }
            }

            req.Reply = MiniJson.Serialize(reply);
            req.Done.Set();
            busy = false;
            if (quitting)
            {
                yield return new WaitForSecondsRealtime(0.3f);
                recorder?.Flush();
                Application.Quit();
            }
        }

        static void Fail(Dictionary<string, object> reply, string error)
        {
            reply["ok"] = false;
            reply["error"] = error;
        }

        static void Run(Dictionary<string, object> reply, Func<object> body)
        {
            try
            {
                reply["result"] = body();
                reply["ok"] = true;
            }
            catch (Exception e)
            {
                Fail(reply, $"{e.GetType().Name}: {e.Message}");
            }
        }

        static string Guard(Action body)
        {
            try { body(); return null; }
            catch (Exception e)
            {
                string where = FirstFrame(e.StackTrace);
                Debug.LogWarning($"[AI Playtester] game threw {e.GetType().Name}: {e.Message}\n{e.StackTrace}");
                return string.IsNullOrEmpty(where) ? $"{e.GetType().Name}: {e.Message}" : $"{e.GetType().Name}: {e.Message} (at {where})";
            }
        }

        object Hello() => new Dictionary<string, object>
        {
            ["protocol"] = ProtocolVersion,
            ["game"] = game.GameName,
            ["engine"] = "Unity " + Application.unityVersion,
            ["actions"] = game.Actions,
            ["teleports"] = game.Teleports,
            ["zones"] = game.Zones,
            ["bugs"] = game.BugIds,
            ["frame"] = new Dictionary<string, object> { ["w"] = frameWidth, ["h"] = frameHeight },
        };

        object NavPath(IDictionary<string, object> args)
        {
            args.TryGetValue("to", out var to);
            Vector3 target;
            if (to is string name)
            {
                if (!game.TryGetTeleport(name, out target)) throw new ArgumentException($"unknown teleport '{name}'");
            }
            else if (to is IList<object> p && p.Count >= 3)
                target = new Vector3((float)MiniJson.ToDouble(p[0]), (float)MiniJson.ToDouble(p[1]), (float)MiniJson.ToDouble(p[2]));
            else throw new ArgumentException("nav_path needs 'to': [x, y, z] or a teleport name");
            return game.NavPath(target);
        }

        object Observation(double frameMs)
        {
            var state = new Dictionary<string, object>();
            string error = Guard(() => game.WriteState(state));
            if (error != null) ReportError(error);
            state["fps"] = Math.Round(1000.0 / frameMs, 1);
            if (recorder != null) state["rec_frame"] = recorder.Count - 1;
            state["frame_ms"] = Math.Round(frameMs, 1);
            lock (Gate)
            {
                state["events"] = new List<Dictionary<string, object>>(Events);
                state["errors"] = new List<string>(Errors);
                Events.Clear();
                Errors.Clear();
            }
            return new Dictionary<string, object>
            {
                ["step"] = stepCount,
                ["frame"] = CaptureJpegBase64(),
                ["state"] = state,
            };
        }

        /// <summary>Grabs what the player sees (3D view plus HUD), scaled down to the agent's frame size.</summary>
        string CaptureJpegBase64()
        {
            var full = ScreenCapture.CaptureScreenshotAsTexture();
            var rt = RenderTexture.GetTemporary(frameWidth, frameHeight, 0, RenderTextureFormat.ARGB32);
            Graphics.Blit(full, rt);
            var previous = RenderTexture.active;
            RenderTexture.active = rt;
            if (small == null || small.width != frameWidth || small.height != frameHeight)
                small = new Texture2D(frameWidth, frameHeight, TextureFormat.RGB24, false);
            small.ReadPixels(new Rect(0, 0, frameWidth, frameHeight), 0, 0, false);
            small.Apply(false);
            RenderTexture.active = previous;
            RenderTexture.ReleaseTemporary(rt);
            Destroy(full);
            return Convert.ToBase64String(small.EncodeToJPG(jpegQuality));
        }
    }
}
