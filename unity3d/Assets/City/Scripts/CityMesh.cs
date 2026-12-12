using System.Collections.Generic;
using UnityEngine;

namespace GlitchCity
{
    /// <summary>Procedural meshes with UVs in metres, so one material tiles at the same scale on every building.</summary>
    public static class CityMesh
    {
        sealed class Builder
        {
            public readonly List<Vector3> v = new List<Vector3>();
            public readonly List<Vector3> n = new List<Vector3>();
            public readonly List<Vector2> uv = new List<Vector2>();
            public readonly List<int> tri = new List<int>();

            /// <summary>A rectangle centred at c with normal nrm, spanning uLen along ua and vLen along va.</summary>
            public void Face(Vector3 c, Vector3 nrm, Vector3 ua, Vector3 va, float uLen, float vLen, float uvMetres, Vector2 uvOffset = default)
            {
                int b = v.Count;
                Vector3 hu = ua * (uLen * 0.5f), hv = va * (vLen * 0.5f);
                v.Add(c - hu - hv); v.Add(c + hu - hv); v.Add(c + hu + hv); v.Add(c - hu + hv);
                float u1 = uLen / uvMetres, v1 = vLen / uvMetres;
                uv.Add(uvOffset + new Vector2(0, 0)); uv.Add(uvOffset + new Vector2(u1, 0));
                uv.Add(uvOffset + new Vector2(u1, v1)); uv.Add(uvOffset + new Vector2(0, v1));
                for (int i = 0; i < 4; i++) n.Add(nrm);
                // Unity's front faces wind clockwise as seen from the normal's side: pick the order that matches.
                if (Vector3.Dot(Vector3.Cross(v[b + 1] - v[b], v[b + 2] - v[b]), nrm) > 0)
                    tri.AddRange(new[] { b, b + 1, b + 2, b, b + 2, b + 3 });
                else
                    tri.AddRange(new[] { b, b + 2, b + 1, b, b + 3, b + 2 });
            }

            public Mesh ToMesh(string name)
            {
                var m = new Mesh { name = name };
                if (v.Count > 65000) m.indexFormat = UnityEngine.Rendering.IndexFormat.UInt32;
                m.SetVertices(v);
                m.SetNormals(n);
                m.SetUVs(0, uv);
                m.SetTriangles(tri, 0);
                m.RecalculateTangents();
                m.RecalculateBounds();
                return m;
            }
        }

        /// <summary>A box centred at the origin.</summary>
        public static Mesh Box(Vector3 size, float uvMetres, bool bottom = false)
        {
            var b = new Builder();
            Vector3 h = size * 0.5f;
            b.Face(new Vector3(h.x, 0, 0), Vector3.right, Vector3.forward, Vector3.up, size.z, size.y, uvMetres);
            b.Face(new Vector3(-h.x, 0, 0), Vector3.left, Vector3.forward, Vector3.up, size.z, size.y, uvMetres);
            b.Face(new Vector3(0, 0, h.z), Vector3.forward, Vector3.right, Vector3.up, size.x, size.y, uvMetres);
            b.Face(new Vector3(0, 0, -h.z), Vector3.back, Vector3.right, Vector3.up, size.x, size.y, uvMetres);
            b.Face(new Vector3(0, h.y, 0), Vector3.up, Vector3.right, Vector3.forward, size.x, size.z, uvMetres);
            if (bottom) b.Face(new Vector3(0, -h.y, 0), Vector3.down, Vector3.right, Vector3.forward, size.x, size.z, uvMetres);
            return b.ToMesh("box");
        }

        /// <summary>A flat upward-facing rectangle centred at the origin; UVs follow world x/z so neighbours line up.</summary>
        public static Mesh Ground(float sx, float sz, float uvMetres, Vector2 worldCorner)
        {
            var b = new Builder();
            b.Face(Vector3.zero, Vector3.up, Vector3.right, Vector3.forward, sx, sz, uvMetres, worldCorner / uvMetres);
            return b.ToMesh("ground");
        }

        /// <summary>Rows of window panes on the four sides of a building, 2 cm proud of the walls.</summary>
        public static Mesh Windows(Vector3 size, float storey = 3.5f, float spacing = 3f, float w = 1.3f, float hgt = 1.7f)
        {
            var b = new Builder();
            Vector3 half = size * 0.5f;
            const float proud = 0.02f;
            int floors = Mathf.Max(1, Mathf.FloorToInt((size.y - 1f) / storey));
            for (int f = 0; f < floors; f++)
            {
                float y = -half.y + 1.6f + f * storey + hgt * 0.5f;
                if (y + hgt * 0.5f > half.y - 0.4f) break;
                AddRow(b, size.x, spacing, w, hgt, i => new Vector3(i, y, half.z + proud), Vector3.forward, Vector3.right);
                AddRow(b, size.x, spacing, w, hgt, i => new Vector3(i, y, -half.z - proud), Vector3.back, Vector3.right);
                AddRow(b, size.z, spacing, w, hgt, i => new Vector3(half.x + proud, y, i), Vector3.right, Vector3.forward);
                AddRow(b, size.z, spacing, w, hgt, i => new Vector3(-half.x - proud, y, i), Vector3.left, Vector3.forward);
            }
            return b.ToMesh("windows");
        }

        static void AddRow(Builder b, float length, float spacing, float w, float h, System.Func<float, Vector3> at, Vector3 nrm, Vector3 along)
        {
            int count = Mathf.FloorToInt((length - 1.5f) / spacing);
            if (count < 1) return;
            float start = -(count - 1) * spacing * 0.5f;
            for (int i = 0; i < count; i++)
                b.Face(at(start + i * spacing), nrm, along, Vector3.up, w, h, 1f);
        }
    }
}
