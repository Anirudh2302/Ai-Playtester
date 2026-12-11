using System.Collections;
using System.Globalization;
using System.Text;

namespace Playtester
{
    /// <summary>Tiny JSON writer for dictionaries and lists (JsonUtility cannot serialise them).</summary>
    public static class MiniJson
    {
        public static string Write(object o) { var sb = new StringBuilder(); W(sb, o); return sb.ToString(); }

        static void W(StringBuilder sb, object o)
        {
            switch (o)
            {
                case null: sb.Append("null"); break;
                case string s: Str(sb, s); break;
                case bool b: sb.Append(b ? "true" : "false"); break;
                case float f: sb.Append(f.ToString("0.###", CultureInfo.InvariantCulture)); break;
                case double d: sb.Append(d.ToString("0.###", CultureInfo.InvariantCulture)); break;
                case int or long: sb.Append(System.Convert.ToString(o, CultureInfo.InvariantCulture)); break;
                case IDictionary dict:
                    sb.Append('{'); bool first = true;
                    foreach (DictionaryEntry e in dict)
                    { if (!first) sb.Append(','); first = false; Str(sb, e.Key.ToString()); sb.Append(':'); W(sb, e.Value); }
                    sb.Append('}'); break;
                case IEnumerable list:
                    sb.Append('['); bool f1 = true;
                    foreach (var item in list) { if (!f1) sb.Append(','); f1 = false; W(sb, item); }
                    sb.Append(']'); break;
                default: Str(sb, o.ToString()); break;
            }
        }

        static void Str(StringBuilder sb, string s)
        {
            sb.Append('"');
            foreach (var ch in s)
            {
                switch (ch)
                {
                    case '"': sb.Append("\\\""); break;
                    case '\\': sb.Append("\\\\"); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': break;
                    case '\t': sb.Append("\\t"); break;
                    default: if (ch < ' ') sb.Append(' '); else sb.Append(ch); break;
                }
            }
            sb.Append('"');
        }
    }
}
