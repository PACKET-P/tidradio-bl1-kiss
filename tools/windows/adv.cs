// adv.exe MAC SECONDS: every advertisement section (type, hex) and the manufacturer data from one device, active scan
using System; using System.Threading; using System.Collections.Generic;
using Windows.Devices.Bluetooth.Advertisement; using Windows.Storage.Streams;
public static class A {
  static string Hex(IBuffer b) { var r = DataReader.FromBuffer(b); var a = new byte[b.Length]; r.ReadBytes(a); return BitConverter.ToString(a).Replace("-", ""); }
  public static void Main(string[] args) {
    ulong mac = Convert.ToUInt64(args[0], 16); int secs = int.Parse(args[1]);
    var seen = new HashSet<string>();
    var w = new BluetoothLEAdvertisementWatcher(); w.ScanningMode = BluetoothLEScanningMode.Active;
    w.Received += (s, a) => {
      if (a.BluetoothAddress != mac) return;
      foreach (var d in a.Advertisement.DataSections) { string l = a.AdvertisementType + " type=0x" + d.DataType.ToString("x2") + " " + Hex(d.Data); if (seen.Add(l)) Console.WriteLine(l); }
      foreach (var m in a.Advertisement.ManufacturerData) { string l = "MFR company=0x" + m.CompanyId.ToString("x4") + " " + Hex(m.Data); if (seen.Add(l)) Console.WriteLine(l); }
    };
    w.Start(); Thread.Sleep(secs * 1000); w.Stop();
  }
}
