using System;
using System.Collections.Generic;
using System.Globalization;

namespace AiPlaytester
{
    /// <summary>Command-line flags the agent passes when it launches a build, e.g. -playtester-port 7777 -bugs 1,4.</summary>
    public static class PlaytesterArgs
    {
        public static string Get(string flag, string fallback = null)
        {
            var args = Environment.GetCommandLineArgs();
            for (int i = 0; i < args.Length - 1; i++)
                if (string.Equals(args[i], flag, StringComparison.OrdinalIgnoreCase))
                    return args[i + 1];
            return fallback;
        }

        public static int GetInt(string flag, int fallback) =>
            int.TryParse(Get(flag), NumberStyles.Integer, CultureInfo.InvariantCulture, out int v) ? v : fallback;

        /// <summary>Parses "1,4,9" into ints; returns an empty list when the flag is missing.</summary>
        public static List<int> GetInts(string flag)
        {
            var result = new List<int>();
            var raw = Get(flag);
            if (string.IsNullOrEmpty(raw)) return result;
            foreach (var part in raw.Split(new[] { ',', ';', ' ' }, StringSplitOptions.RemoveEmptyEntries))
                if (int.TryParse(part, NumberStyles.Integer, CultureInfo.InvariantCulture, out int v))
                    result.Add(v);
            return result;
        }
    }
}
