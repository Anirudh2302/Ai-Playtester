using System;
using System.Collections.Concurrent;
using System.IO;
using System.Net;
using System.Net.Sockets;
using System.Text;
using System.Threading;

namespace AiPlaytester
{
    /// <summary>One request from the agent, waiting for the main thread to answer it.</summary>
    internal sealed class PendingRequest
    {
        public readonly string Line;
        public string Reply;
        public bool CloseAfter;
        public readonly ManualResetEventSlim Done = new ManualResetEventSlim(false);
        public PendingRequest(string line) { Line = line; }
    }

    /// <summary>
    /// The network half of the SDK: a TCP listener on 127.0.0.1 that reads one JSON request per line, hands it to the
    /// main thread and writes the answer back. One client at a time, one request in flight (protocol v1).
    /// </summary>
    internal sealed class PlaytesterServer : IDisposable
    {
        readonly TcpListener listener;
        readonly Thread thread;
        volatile bool running = true;
        volatile TcpClient client;
        volatile PendingRequest current;

        public readonly ConcurrentQueue<PendingRequest> Requests = new ConcurrentQueue<PendingRequest>();
        public int Port { get; }
        public volatile bool ClientConnected;

        public PlaytesterServer(int port)
        {
            listener = new TcpListener(IPAddress.Loopback, port);
            listener.Start();
            Port = ((IPEndPoint)listener.LocalEndpoint).Port;
            thread = new Thread(Loop) { IsBackground = true, Name = "AiPlaytester server" };
            thread.Start();
        }

        void Loop()
        {
            var utf8 = new UTF8Encoding(false);
            while (running)
            {
                TcpClient c;
                try { c = listener.AcceptTcpClient(); }
                catch (Exception) { if (!running) return; continue; }

                client = c;
                c.NoDelay = true;
                ClientConnected = true;
                try
                {
                    var stream = c.GetStream();
                    var reader = new StreamReader(stream, utf8);
                    var writer = new StreamWriter(stream, utf8) { NewLine = "\n", AutoFlush = true };
                    string line;
                    while (running && (line = reader.ReadLine()) != null)
                    {
                        if (line.Trim().Length == 0) continue;
                        var req = new PendingRequest(line);
                        current = req;
                        Requests.Enqueue(req);
                        req.Done.Wait();
                        current = null;
                        if (!running) break;
                        writer.WriteLine(req.Reply);
                        if (req.CloseAfter) break;
                    }
                }
                catch (IOException) { }
                catch (ObjectDisposedException) { }
                catch (SocketException) { }
                finally
                {
                    ClientConnected = false;
                    try { c.Close(); } catch (Exception) { }
                    client = null;
                }
            }
        }

        public void Dispose()
        {
            running = false;
            try { listener.Stop(); } catch (Exception) { }
            try { client?.Close(); } catch (Exception) { }
            var req = current;
            if (req != null) { req.Reply = "{}"; req.Done.Set(); }
            while (Requests.TryDequeue(out var r)) r.Done.Set();
        }
    }
}
