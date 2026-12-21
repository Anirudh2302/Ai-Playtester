using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.Text;
using UnityEngine;

namespace AiPlaytester
{
    /// <summary>Small JSON reader and writer. Objects parse to Dictionary&lt;string, object&gt;, arrays to
    /// List&lt;object&gt;, numbers to long or double. Unity's JsonUtility cannot read free-form objects.</summary>
    public static class MiniJson
    {
        public static object Parse(string text) => new Parser(text).ParseRoot();

        public static string Serialize(object value)
        {
            var sb = new StringBuilder(256);
            Write(sb, value);
            return sb.ToString();
        }

        // ------------------------------------------------------------------ typed helpers for parsed objects
        public static bool Has(IDictionary<string, object> d, string key) => d != null && d.TryGetValue(key, out var v) && v != null;

        public static string GetString(IDictionary<string, object> d, string key, string fallback = null) =>
            d != null && d.TryGetValue(key, out var v) && v != null ? Convert.ToString(v, CultureInfo.InvariantCulture) : fallback;

        public static double GetDouble(IDictionary<string, object> d, string key, double fallback = 0) =>
            d != null && d.TryGetValue(key, out var v) && v != null ? ToDouble(v) : fallback;

        public static float GetFloat(IDictionary<string, object> d, string key, float fallback = 0) => (float)GetDouble(d, key, fallback);

        public static int GetInt(IDictionary<string, object> d, string key, int fallback = 0) =>
            d != null && d.TryGetValue(key, out var v) && v != null ? (int)Math.Round(ToDouble(v)) : fallback;

        public static bool GetBool(IDictionary<string, object> d, string key, bool fallback = false) =>
            d != null && d.TryGetValue(key, out var v) && v is bool b ? b : fallback;

        public static IDictionary<string, object> GetObject(IDictionary<string, object> d, string key) =>
            d != null && d.TryGetValue(key, out var v) ? v as IDictionary<string, object> : null;

        public static IList<object> GetList(IDictionary<string, object> d, string key) =>
            d != null && d.TryGetValue(key, out var v) ? v as IList<object> : null;

        public static double ToDouble(object v) => v switch
        {
            long l => l,
            int i => i,
            double x => x,
            float f => f,
            bool b => b ? 1 : 0,
            string s => double.Parse(s, CultureInfo.InvariantCulture),
            _ => Convert.ToDouble(v, CultureInfo.InvariantCulture),
        };

        // ------------------------------------------------------------------ writer
        static void Write(StringBuilder sb, object v)
        {
            switch (v)
            {
                case null: sb.Append("null"); break;
                case string s: WriteString(sb, s); break;
                case bool b: sb.Append(b ? "true" : "false"); break;
                case float f: WriteNumber(sb, f); break;
                case double x: WriteNumber(sb, x); break;
                case int _:
                case long _:
                case short _:
                case byte _:
                case uint _:
                case ulong _: sb.Append(Convert.ToString(v, CultureInfo.InvariantCulture)); break;
                case Vector3 p: sb.Append('['); WriteNumber(sb, p.x); sb.Append(','); WriteNumber(sb, p.y); sb.Append(','); WriteNumber(sb, p.z); sb.Append(']'); break;
                case Vector2 q: sb.Append('['); WriteNumber(sb, q.x); sb.Append(','); WriteNumber(sb, q.y); sb.Append(']'); break;
                case IDictionary dict:
                    sb.Append('{');
                    bool first = true;
                    foreach (DictionaryEntry e in dict)
                    {
                        if (!first) sb.Append(',');
                        first = false;
                        WriteString(sb, Convert.ToString(e.Key, CultureInfo.InvariantCulture));
                        sb.Append(':');
                        Write(sb, e.Value);
                    }
                    sb.Append('}');
                    break;
                case IEnumerable list:
                    sb.Append('[');
                    bool firstItem = true;
                    foreach (var item in list)
                    {
                        if (!firstItem) sb.Append(',');
                        firstItem = false;
                        Write(sb, item);
                    }
                    sb.Append(']');
                    break;
                default: WriteString(sb, v.ToString()); break;
            }
        }

        static void WriteNumber(StringBuilder sb, double x)
        {
            if (double.IsNaN(x) || double.IsInfinity(x)) { sb.Append("null"); return; }
            sb.Append(Math.Round(x, 4).ToString("0.####", CultureInfo.InvariantCulture));
        }

        static void WriteString(StringBuilder sb, string s)
        {
            sb.Append('"');
            foreach (char c in s)
            {
                switch (c)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    case '\b': sb.Append("\\b"); break;
                    case '\f': sb.Append("\\f"); break;
                    default:
                        if (c < ' ') sb.Append("\\u").Append(((int)c).ToString("x4"));
                        else sb.Append(c);
                        break;
                }
            }
            sb.Append('"');
        }

        // ------------------------------------------------------------------ reader
        sealed class Parser
        {
            readonly string s;
            int i;

            public Parser(string text) { s = text ?? ""; }

            public object ParseRoot()
            {
                var v = Value();
                Ws();
                if (i < s.Length) throw Error("trailing characters");
                return v;
            }

            FormatException Error(string what) => new FormatException($"JSON {what} at position {i}");

            void Ws() { while (i < s.Length && char.IsWhiteSpace(s[i])) i++; }

            char Peek() { Ws(); if (i >= s.Length) throw Error("ended early"); return s[i]; }

            object Value()
            {
                switch (Peek())
                {
                    case '{': return Obj();
                    case '[': return Arr();
                    case '"': return Str();
                    case 't': Word("true"); return true;
                    case 'f': Word("false"); return false;
                    case 'n': Word("null"); return null;
                    default: return Num();
                }
            }

            void Word(string w)
            {
                if (i + w.Length > s.Length || string.CompareOrdinal(s, i, w, 0, w.Length) != 0) throw Error("bad literal");
                i += w.Length;
            }

            Dictionary<string, object> Obj()
            {
                var d = new Dictionary<string, object>();
                i++;
                if (Peek() == '}') { i++; return d; }
                while (true)
                {
                    if (Peek() != '"') throw Error("expected a key");
                    string k = Str();
                    if (Peek() != ':') throw Error("expected ':'");
                    i++;
                    d[k] = Value();
                    char c = Peek();
                    i++;
                    if (c == ',') continue;
                    if (c == '}') return d;
                    throw Error("expected ',' or '}'");
                }
            }

            List<object> Arr()
            {
                var l = new List<object>();
                i++;
                if (Peek() == ']') { i++; return l; }
                while (true)
                {
                    l.Add(Value());
                    char c = Peek();
                    i++;
                    if (c == ',') continue;
                    if (c == ']') return l;
                    throw Error("expected ',' or ']'");
                }
            }

            string Str()
            {
                i++; // opening quote
                var sb = new StringBuilder();
                while (true)
                {
                    if (i >= s.Length) throw Error("unterminated string");
                    char c = s[i++];
                    if (c == '"') return sb.ToString();
                    if (c != '\\') { sb.Append(c); continue; }
                    if (i >= s.Length) throw Error("bad escape");
                    char e = s[i++];
                    switch (e)
                    {
                        case 'n': sb.Append('\n'); break;
                        case 'r': sb.Append('\r'); break;
                        case 't': sb.Append('\t'); break;
                        case 'b': sb.Append('\b'); break;
                        case 'f': sb.Append('\f'); break;
                        case 'u':
                            if (i + 4 > s.Length) throw Error("bad \\u escape");
                            sb.Append((char)Convert.ToInt32(s.Substring(i, 4), 16));
                            i += 4;
                            break;
                        default: sb.Append(e); break; // \" \\ \/
                    }
                }
            }

            object Num()
            {
                int start = i;
                while (i < s.Length && "+-0123456789.eE".IndexOf(s[i]) >= 0) i++;
                if (i == start) throw Error("unexpected character");
                string t = s.Substring(start, i - start);
                if (t.IndexOfAny(new[] { '.', 'e', 'E' }) < 0 &&
                    long.TryParse(t, NumberStyles.Integer, CultureInfo.InvariantCulture, out long l))
                    return l;
                return double.Parse(t, NumberStyles.Float, CultureInfo.InvariantCulture);
            }
        }
    }
}
