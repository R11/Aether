// Aether Card Manager, GPL-3.0-or-later.
// BPS patches. The vector is python-bps 5's (an independent writer, PyPI "python-bps"): its bpsasm text with a
// metadata block, a 130-byte SourceRead (a two-byte action), a SourceCopy forward then back, a TargetCopy and a 139-byte
// run that each read what they write, written with its write_bps and applied with its apply_to_files before it was pasted.
using VibeMenuCardManager.Core.Online;

namespace VibeMenuCardManager.Tests.Online;

public class BpsTests
{
    static byte[] Source() => [.. Enumerable.Range(0, 300).Select(i => (byte)((i * 7 + 3) % 251))];

    static byte[] Target()
    {
        var s = Source();
        return [.. s[..130], .. "AB"u8.ToArray(), .. s[150..160], .. s[5..9], .. "ABABAB"u8.ToArray(), .. Enumerable.Repeat((byte)'Z', 140), .. s[200..300]];
    }

    static byte[] Patch() => Convert.FromHexString(
        "425053312c810882876165746865720a0483854142a62c818e37818541428f2481815a2b83840e827e8172ec52223ca7d043d19398da");

    [Fact]
    public void The_python_bps_vector_applies()
    {
        var h = Bps.Header(Patch());
        Assert.Equal((300L, 392L, "aether\n", 0x2252EC72u, 0x43D0A73Cu), (h.SourceSize, h.TargetSize, h.Metadata, h.SourceCrc, h.TargetCrc));
        Assert.Equal(Target(), Bps.Apply(Source(), Patch()));
    }

    [Fact]
    public void A_damaged_or_short_patch_is_refused()
    {
        var p = Patch();
        p[20] ^= 1;
        Assert.Contains("CRC32", Assert.Throws<BpsException>(() => Bps.Apply(Source(), p)).Message);
        Assert.Throws<BpsException>(() => Bps.Apply(Source(), Patch()[..^1]));
        Assert.Throws<BpsException>(() => Bps.Apply(Source(), "BPS0"u8.ToArray()));
    }

    [Fact]
    public void Another_source_is_refused()
    {
        var s = Source();
        s[299] ^= 0xFF;
        Assert.Contains("source's CRC32", Assert.Throws<BpsException>(() => Bps.Apply(s, Patch())).Message);
        Assert.Contains("299 B", Assert.Throws<BpsException>(() => Bps.Apply(Source()[..299], Patch())).Message);
    }

    [Fact]
    public void A_result_of_another_CRC_is_refused()
    {
        // the target CRC changed and the patch CRC re-signed, so only the result check can refuse it
        var p = Patch();
        p[^8] ^= 1;
        System.Buffers.Binary.BinaryPrimitives.WriteUInt32LittleEndian(p.AsSpan(p.Length - 4), Bps.Crc(p.AsSpan(0, p.Length - 4)));
        Assert.Contains("result's CRC32", Assert.Throws<BpsException>(() => Bps.Apply(Source(), p)).Message);
    }

    [Fact]
    public void Round_trips_through_this_tests_writer()
    {
        var rnd = new Random(7);
        for (int k = 0; k < 20; k++)
        {
            var s = new byte[rnd.Next(1, 5000)]; rnd.NextBytes(s);
            var t = new byte[rnd.Next(1, 5000)]; rnd.NextBytes(t);
            int keep = Math.Min(s.Length, t.Length) / 2;
            s.AsSpan(0, keep).CopyTo(t);
            Assert.Equal(t, Bps.Apply(s, BpsWriter.Simple(s, t)));
        }
    }
}

/// <summary>A test-only writer: SourceRead for the shared head, TargetRead for the rest (as ddtool/bps.py writes).</summary>
public static class BpsWriter
{
    static void Num(List<byte> o, long v)
    {
        while (true)
        {
            byte x = (byte)(v & 0x7F);
            v >>= 7;
            if (v == 0) { o.Add((byte)(0x80 | x)); return; }
            o.Add(x);
            v--;
        }
    }

    public static byte[] Simple(byte[] s, byte[] t)
    {
        var o = new List<byte>("BPS1"u8.ToArray());
        Num(o, s.Length); Num(o, t.Length); Num(o, 0);
        int same = 0;
        while (same < Math.Min(s.Length, t.Length) && s[same] == t[same]) same++;
        if (same > 0) Num(o, (long)(same - 1) << 2);
        if (t.Length > same) { Num(o, ((long)(t.Length - same - 1) << 2) | 1); o.AddRange(t[same..]); }
        foreach (var c in new[] { Bps.Crc(s), Bps.Crc(t) }) o.AddRange(BitConverter.GetBytes(c));
        o.AddRange(BitConverter.GetBytes(Bps.Crc(o.ToArray())));
        return [.. o];
    }
}
