using System;
using System.IO;
using System.Threading;
using UnityEngine;
using UnityEngine.Experimental.Rendering;
using UnityEngine.Rendering;

namespace AiPlaytester
{
    /// <summary>
    /// Optional full-resolution recording for demo videos and bug evidence: launch with -playtester-record DIR and the
    /// host saves every frame the agent's steps render as DIR/000000.jpg, 000001.jpg, ... The frame index is also sent
    /// to the agent as state "rec_frame", so a run's decisions can be lined up with the footage afterwards.
    /// Readback is asynchronous and JPEG encoding runs on worker threads, so measured frame times stay honest.
    /// </summary>
    public sealed class PlaytesterRecorder
    {
        readonly string dir;
        RenderTexture target;
        int pending;

        public int Count { get; private set; }

        PlaytesterRecorder(string dir)
        {
            this.dir = dir;
            Directory.CreateDirectory(dir);
        }

        /// <summary>A recorder if the game was launched with -playtester-record DIR, otherwise null.</summary>
        public static PlaytesterRecorder FromArgs()
        {
            string dir = PlaytesterArgs.Get("-playtester-record");
            return string.IsNullOrEmpty(dir) ? null : new PlaytesterRecorder(dir);
        }

        /// <summary>Queue the current screen (call at the end of a frame). Returns the frame's index.</summary>
        public int Capture()
        {
            int w = Screen.width, h = Screen.height;
            if (target == null || target.width != w || target.height != h)
            {
                if (target != null) target.Release();
                target = new RenderTexture(w, h, 0, RenderTextureFormat.ARGB32);
            }
            ScreenCapture.CaptureScreenshotIntoRenderTexture(target);
            int index = Count++;
            bool flip = SystemInfo.graphicsUVStartsAtTop;   // D3D: the capture arrives upside down
            string path = Path.Combine(dir, $"{index:000000}.jpg");
            Interlocked.Increment(ref pending);
            AsyncGPUReadback.Request(target, 0, TextureFormat.RGBA32, req =>
            {
                if (req.hasError) { Interlocked.Decrement(ref pending); return; }
                byte[] data = req.GetData<byte>().ToArray();
                ThreadPool.QueueUserWorkItem(_ =>
                {
                    try
                    {
                        if (flip) FlipRows(data, w * 4, h);
                        byte[] jpg = ImageConversion.EncodeArrayToJPG(data, GraphicsFormat.R8G8B8A8_UNorm, (uint)w, (uint)h, 0, 85);
                        File.WriteAllBytes(path, jpg);
                    }
                    catch (Exception e) { Debug.LogWarning("[AI Playtester] recorder: " + e.Message); }
                    finally { Interlocked.Decrement(ref pending); }
                });
            });
            return index;
        }

        /// <summary>Block until every queued frame is on disk (at most a few seconds), e.g. before quitting.</summary>
        public void Flush(float timeoutSeconds = 10f)
        {
            AsyncGPUReadback.WaitAllRequests();
            var until = DateTime.UtcNow.AddSeconds(timeoutSeconds);
            while (Volatile.Read(ref pending) > 0 && DateTime.UtcNow < until) Thread.Sleep(10);
        }

        static void FlipRows(byte[] data, int stride, int rows)
        {
            var tmp = new byte[stride];
            for (int top = 0, bottom = rows - 1; top < bottom; top++, bottom--)
            {
                Buffer.BlockCopy(data, top * stride, tmp, 0, stride);
                Buffer.BlockCopy(data, bottom * stride, data, top * stride, stride);
                Buffer.BlockCopy(tmp, 0, data, bottom * stride, stride);
            }
        }
    }
}
