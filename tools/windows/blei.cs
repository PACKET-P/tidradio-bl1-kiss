// blei.exe MAC: subscribe to every notify characteristic, print "N <char> <hex>" per notification; stdin lines
// "W <char-fragment> <hex>" write (with response if the characteristic allows), "Q" quits. Line-buffered for a driver.
using System; using System.Text; using System.Threading; using System.Collections.Generic;
using Windows.Devices.Bluetooth; using Windows.Devices.Bluetooth.GenericAttributeProfile; using Windows.Storage.Streams;
public static class B {
  static T W<T>(Windows.Foundation.IAsyncOperation<T> op) { while (op.Status == Windows.Foundation.AsyncStatus.Started) Thread.Sleep(10); return op.GetResults(); }
  static string Hex(IBuffer b) { var r = DataReader.FromBuffer(b); var a = new byte[b.Length]; r.ReadBytes(a); return BitConverter.ToString(a).Replace("-", ""); }
  public static void Main(string[] args) {
    var dev = W(BluetoothLEDevice.FromBluetoothAddressAsync(Convert.ToUInt64(args[0], 16)));
    if (dev == null) { Console.WriteLine("E no device"); return; }
    var all = new List<GattCharacteristic>();
    var sr = W(dev.GetGattServicesAsync(BluetoothCacheMode.Uncached));
    foreach (var s in sr.Services) { var cr = W(s.GetCharacteristicsAsync(BluetoothCacheMode.Uncached)); foreach (var c in cr.Characteristics) all.Add(c); }
    if (all.Count == 0) { Console.WriteLine("E no connection"); return; }
    foreach (var c in all) {
      if ((c.CharacteristicProperties & GattCharacteristicProperties.Notify) == 0) continue;
      string tag = c.Uuid.ToString().Substring(4, 4);
      var h = new Windows.Foundation.TypedEventHandler<GattCharacteristic, GattValueChangedEventArgs>((ch, e) => { Console.WriteLine("N " + tag + " " + Hex(e.CharacteristicValue)); Console.Out.Flush(); });
      typeof(GattCharacteristic).GetMethod("add_ValueChanged").Invoke(c, new object[]{h});
      W(c.WriteClientCharacteristicConfigurationDescriptorAsync(GattClientCharacteristicConfigurationDescriptorValue.Notify));
    }
    Console.WriteLine("R ready"); Console.Out.Flush();
    string line;
    while ((line = Console.In.ReadLine()) != null) {
      var p = line.Trim().Split(' ');
      if (p[0] == "Q") break;
      if (p[0] == "C") { Console.WriteLine("C " + dev.ConnectionStatus); Console.Out.Flush(); continue; }
      if (p[0] != "W" || p.Length < 3) continue;
      GattCharacteristic ch = null; foreach (var c in all) if (c.Uuid.ToString().Contains(p[1])) { ch = c; break; }
      if (ch == null) { Console.WriteLine("E no char " + p[1]); continue; }
      var data = new byte[p[2].Length / 2]; for (int k = 0; k < data.Length; k++) data[k] = Convert.ToByte(p[2].Substring(2 * k, 2), 16);
      var w = new DataWriter(); w.WriteBytes(data);
      var opt = (ch.CharacteristicProperties & GattCharacteristicProperties.Write) != 0 ? GattWriteOption.WriteWithResponse : GattWriteOption.WriteWithoutResponse;
      Console.WriteLine("S " + W(ch.WriteValueAsync(w.DetachBuffer(), opt))); Console.Out.Flush();
    }
    dev.Dispose();
  }
}
