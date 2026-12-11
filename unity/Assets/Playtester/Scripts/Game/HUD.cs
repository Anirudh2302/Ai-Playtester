using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Coin counter, score, timer, pause and crash overlays. Built from world-space TextMesh objects
    /// parented to the camera, so they appear in the ML-Agents camera observations and in clips
    /// (IMGUI and screen-space canvases would be invisible to the camera sensor).
    /// </summary>
    public class HUD : MonoBehaviour
    {
        Camera cam;
        TextMesh coins, score, timerText, banner;
        GameObject pauseBox, crashBox;
        float timer;

        public void Build(Camera camera)
        {
            cam = camera;
            var font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
            coins = Text("coins", font, TextAnchor.UpperLeft);
            score = Text("score", font, TextAnchor.UpperRight);
            timerText = Text("timer", font, TextAnchor.UpperRight);
            banner = Text("banner", font, TextAnchor.MiddleCenter);
            pauseBox = Quad("pause_box", new Color(0, 0, 0, 0.7f), new Vector2(6, 2), 1f);
            crashBox = Quad("crash_box", Color.black, new Vector2(100, 100), 0.5f);
        }

        TextMesh Text(string name, Font font, TextAnchor anchor)
        {
            var go = new GameObject(name);
            go.transform.SetParent(cam.transform, false);
            var t = go.AddComponent<TextMesh>();
            t.font = font; t.anchor = anchor; t.fontSize = 48; t.characterSize = 0.08f; t.color = Color.black;
            var mr = go.GetComponent<MeshRenderer>();
            mr.material = font.material; mr.sortingOrder = 100;
            return t;
        }

        GameObject Quad(string name, Color c, Vector2 size, float z)
        {
            var go = new GameObject(name);
            go.transform.SetParent(cam.transform, false);
            go.transform.localPosition = new Vector3(0, 0, z + 1f);
            go.transform.localScale = new Vector3(size.x, size.y, 1);
            Art.Paint(go, Art.Square, c, 90);
            return go;
        }

        public void ResetTimer() => timer = 0f;

        void LateUpdate()
        {
            var gs = GameState.I;
            if (!gs.Paused && !gs.Crashed) timer += Time.deltaTime;
            float h = cam.orthographicSize, w = h * cam.aspect;
            coins.transform.localPosition = new Vector3(-w + 0.3f, h - 0.2f, 1);
            timerText.transform.localPosition = new Vector3(w - 0.3f, h - 0.2f, 1);
            // Seeded bug 12: at 3+ coins the score label slides on top of the timer.
            bool overlap = BugFlags.On(BugFlags.ScoreOverlap) && gs.Coins >= 3;
            score.transform.localPosition = new Vector3(overlap ? w - 0.6f : w - 5f, h - 0.2f, 1);

            coins.text = $"Coins: {gs.Coins}   Key: {(gs.HasKey ? "yes" : "no")}";
            score.text = $"Score {gs.Coins * 100:00000}";
            timerText.text = $"Time {timer:000.0}";
            pauseBox.SetActive(gs.Paused);
            crashBox.SetActive(gs.Crashed);
            banner.color = gs.Crashed ? Color.red : gs.Paused ? Color.white : new Color(0, 0.4f, 0);
            banner.text = gs.Crashed ? "Unhandled exception - game stopped" : gs.Paused ? "PAUSED"
                        : gs.LevelComplete ? "LEVEL COMPLETE" : "";
            banner.transform.localPosition = new Vector3(0, gs.LevelComplete && !gs.Paused ? h * 0.6f : 0, 0.5f);
        }
    }
}
