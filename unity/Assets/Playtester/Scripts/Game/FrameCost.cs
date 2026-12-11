using System.Collections;
using System.Diagnostics;
using UnityEngine;

namespace Playtester
{
    /// <summary>
    /// Measures how long the game itself takes per frame (Update, LateUpdate and rendering), not
    /// the time spent waiting for the Python agent, and turns it into an equivalent FPS. Real FPS
    /// is useless under ML-Agents because the game is paused while the agent thinks.
    /// </summary>
    [DefaultExecutionOrder(-10000)]
    public class FrameCost : MonoBehaviour
    {
        public static float Fps { get; private set; } = 60f;
        readonly Stopwatch sw = new Stopwatch();
        float smoothMs = 1000f / 60f;

        void OnEnable() { Fps = 60f; StartCoroutine(EndOfFrame()); }

        void Update() => sw.Restart();

        IEnumerator EndOfFrame()
        {
            var wait = new WaitForEndOfFrame();
            while (true)
            {
                yield return wait;
                if (!sw.IsRunning) continue;
                float ms = (float)sw.Elapsed.TotalMilliseconds;
                smoothMs = Mathf.Lerp(smoothMs, ms, 0.3f);
                // A frame that costs less than the 60 FPS budget counts as 60 FPS.
                Fps = Mathf.Min(60f, 1000f / Mathf.Max(smoothMs, 1e-3f));
            }
        }
    }
}
