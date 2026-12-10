# Personnalise le projet Android généré par Capacitor : icône, plein écran, écran toujours allumé.
import glob, json, os
from PIL import Image, ImageDraw

# --- icône Phantom Velocity (dégradé sombre + V rose/cyan)
S = 512
im = Image.new('RGB', (S, S))
d = ImageDraw.Draw(im)
for y in range(S):
    t = y / S
    d.line([(0, y), (S, y)], fill=(int(34 - 26 * t), int(10 - 6 * t), int(66 - 46 * t)))
for i, w in enumerate((10, 6, 4)):
    y = 170 + i * 70
    d.line([(40, y), (150 - i * 20, y)], fill=(56, 225, 255), width=w)
d.polygon([(110, 110), (206, 110), (256, 330), (306, 110), (402, 110), (302, 430), (210, 430)], fill=(255, 61, 127))
d.line([(402, 110), (302, 430)], fill=(56, 225, 255), width=14)
res = 'android/app/src/main/res'
for k, px in {'mdpi': 48, 'hdpi': 72, 'xhdpi': 96, 'xxhdpi': 144, 'xxxhdpi': 192}.items():
    ic = im.resize((px, px), Image.LANCZOS)
    for n in ('ic_launcher', 'ic_launcher_round', 'ic_launcher_foreground'):
        ic.save(f'{res}/mipmap-{k}/{n}.png')
os.system(f'rm -rf {res}/mipmap-anydpi-v26')

# --- plein écran (barre d'état masquée)
p = f'{res}/values/styles.xml'
s = open(p).read()
tag = '<style name="AppTheme.NoActionBar" parent="Theme.AppCompat.DayNight.NoActionBar">'
s = s.replace(tag, tag + '\n        <item name="android:windowFullscreen">true</item>')
open(p, 'w').write(s)

# --- écran toujours allumé + réseau local (mode 2 téléphones)
PVNET_JAVA = r'''package __PKG__;

import android.webkit.JavascriptInterface;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.Inet4Address;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.NetworkInterface;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.Collections;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.atomic.AtomicInteger;

/** Mini réseau local (TCP) pour le mode 2 téléphones : un hôte, un invité, messages JSON ligne par ligne. */
public class PVNet {
  private ServerSocket ss;
  private Socket sock;
  private OutputStream out;
  private int gen = 0;
  private volatile String status = "off";
  private final ConcurrentLinkedQueue<String> q = new ConcurrentLinkedQueue<String>();
  private final ExecutorService wr = Executors.newSingleThreadExecutor();
  private final AtomicInteger pending = new AtomicInteger(0);

  @JavascriptInterface
  public synchronized void close() {
    gen++;
    status = "off";
    try { if (ss != null) ss.close(); } catch (Exception e) { }
    try { if (sock != null) sock.close(); } catch (Exception e) { }
    ss = null; sock = null; out = null;
    q.clear();
  }

  @JavascriptInterface
  public String status() { return status; }

  @JavascriptInterface
  public String ips() {
    StringBuilder b = new StringBuilder();
    try {
      for (NetworkInterface ni : Collections.list(NetworkInterface.getNetworkInterfaces())) {
        if (!ni.isUp() || ni.isLoopback()) continue;
        for (InetAddress a : Collections.list(ni.getInetAddresses())) {
          if (a instanceof Inet4Address && !a.isLoopbackAddress()) {
            if (b.length() > 0) b.append(',');
            b.append(ni.getName()).append('=').append(a.getHostAddress());
          }
        }
      }
    } catch (Exception e) { }
    return b.toString();
  }

  @JavascriptInterface
  public void host(final int port) {
    close();
    final int g;
    synchronized (this) { g = gen; status = "wait"; }
    new Thread(new Runnable() { public void run() {
      try {
        ServerSocket s = new ServerSocket();
        s.setReuseAddress(true);
        s.bind(new InetSocketAddress(port));
        synchronized (PVNet.this) { if (g != gen) { s.close(); return; } ss = s; }
        Socket c = s.accept();
        attach(c, g);
      } catch (Exception e) { if (g == gen) status = "err:" + e.getMessage(); }
    } }).start();
  }

  @JavascriptInterface
  public void join(final String ip, final int port) {
    close();
    final int g;
    synchronized (this) { g = gen; status = "join"; }
    new Thread(new Runnable() { public void run() {
      try {
        Socket c = new Socket();
        c.connect(new InetSocketAddress(ip.trim(), port), 6000);
        attach(c, g);
      } catch (Exception e) { if (g == gen) status = "err:" + e.getMessage(); }
    } }).start();
  }

  private void attach(Socket c, int g) throws IOException {
    c.setTcpNoDelay(true);
    c.setKeepAlive(true);
    synchronized (this) {
      if (g != gen) { c.close(); return; }
      sock = c;
      out = c.getOutputStream();
      status = "conn";
    }
    try {
      BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
      String l;
      while ((l = r.readLine()) != null) {
        q.add(l);
        while (q.size() > 600) q.poll();
      }
    } catch (Exception e) { }
    if (g == gen) status = "lost";
  }

  @JavascriptInterface
  public void send(final String s) {
    if (pending.get() > 80) return;
    pending.incrementAndGet();
    wr.execute(new Runnable() { public void run() {
      try {
        OutputStream o = out;
        if (o != null) { o.write((s + "\n").getBytes("UTF-8")); o.flush(); }
      } catch (Exception e) { status = "lost"; }
      pending.decrementAndGet();
    } });
  }

  @JavascriptInterface
  public String poll() {
    StringBuilder b = new StringBuilder();
    String l;
    int n = 0;
    while (n < 300 && (l = q.poll()) != null) {
      if (b.length() > 0) b.append('\n');
      b.append(l);
      n++;
    }
    return b.toString();
  }
}
'''
for f in glob.glob('android/app/src/main/java/**/MainActivity.java', recursive=True):
    pkg = open(f).read().split('package ')[1].split(';')[0]
    open(os.path.join(os.path.dirname(f), 'PVNet.java'), 'w').write(PVNET_JAVA.replace('__PKG__', pkg))
    open(f, 'w').write(
        f'package {pkg};\nimport android.os.Bundle;\nimport android.view.WindowManager;\nimport com.getcapacitor.BridgeActivity;\n'
        'public class MainActivity extends BridgeActivity {\n'
        '  @Override public void onCreate(Bundle b) {\n'
        '    super.onCreate(b);\n'
        '    getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);\n'
        '    try { getBridge().getWebView().addJavascriptInterface(new PVNet(), "PVNet"); } catch (Exception e) { }\n'
        '  }\n}\n')

# --- paysage automatique (capteur) : plus besoin de tourner à la main
mf = 'android/app/src/main/AndroidManifest.xml'
m = open(mf).read()
m = m.replace('android:launchMode="singleTask"', 'android:launchMode="singleTask" android:screenOrientation="sensorLandscape"', 1)
open(mf, 'w').write(m)

# --- fond sombre
cfg = json.load(open('capacitor.config.json'))
cfg['backgroundColor'] = '#05040a'
json.dump(cfg, open('capacitor.config.json', 'w'), indent=2)
print('Personnalisation terminée')
