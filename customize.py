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

# --- écran toujours allumé + réseau local (mode 2 à 4 téléphones)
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

/** Mini réseau local (TCP) : un hôte et jusqu'à 3 invités (2 à 4 téléphones), messages JSON ligne par ligne. */
public class PVNet {
  private static final int MAXC = 3;
  private static class Cl {
    final int id; final Socket s; final OutputStream out;
    final ExecutorService wr = Executors.newSingleThreadExecutor();
    final AtomicInteger pending = new AtomicInteger(0);
    Cl(int id, Socket s) throws IOException { this.id = id; this.s = s; this.out = s.getOutputStream(); }
  }
  private ServerSocket ss;
  private final Cl[] cl = new Cl[MAXC + 1];
  private boolean hostMode = false;
  private int gen = 0;
  private volatile String status = "off";
  private final ConcurrentLinkedQueue<String> q = new ConcurrentLinkedQueue<String>();

  private void drop(Cl c) {
    if (c == null) return;
    try { c.s.close(); } catch (Exception e) { }
    try { c.wr.shutdownNow(); } catch (Exception e) { }
  }

  @JavascriptInterface
  public synchronized void close() {
    gen++;
    status = "off";
    try { if (ss != null) ss.close(); } catch (Exception e) { }
    ss = null;
    for (int i = 0; i <= MAXC; i++) { drop(cl[i]); cl[i] = null; }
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

  /** Ids des invités connectés, par exemple "1,3". */
  @JavascriptInterface
  public synchronized String clients() {
    StringBuilder b = new StringBuilder();
    for (int i = 1; i <= MAXC; i++) {
      if (cl[i] != null) { if (b.length() > 0) b.append(','); b.append(i); }
    }
    return b.toString();
  }

  private synchronized int count() {
    int n = 0;
    for (int i = 1; i <= MAXC; i++) if (cl[i] != null) n++;
    return n;
  }

  @JavascriptInterface
  public void host(final int port) {
    close();
    final int g;
    synchronized (this) { g = gen; hostMode = true; status = "wait"; }
    new Thread(new Runnable() { public void run() {
      try {
        ServerSocket s = new ServerSocket();
        s.setReuseAddress(true);
        s.bind(new InetSocketAddress(port));
        synchronized (PVNet.this) { if (g != gen) { s.close(); return; } ss = s; }
        while (true) {
          Socket c = s.accept();
          try { attachHost(c, g); } catch (Exception e) { try { c.close(); } catch (Exception e2) { } }
        }
      } catch (Exception e) { if (g == gen) status = "err:" + e.getMessage(); }
    } }).start();
  }

  @JavascriptInterface
  public void join(final String ip, final int port) {
    close();
    final int g;
    synchronized (this) { g = gen; hostMode = false; status = "join"; }
    new Thread(new Runnable() { public void run() {
      try {
        Socket c = new Socket();
        c.connect(new InetSocketAddress(ip.trim(), port), 6000);
        attachGuest(c, g);
      } catch (Exception e) { if (g == gen) status = "err:" + e.getMessage(); }
    } }).start();
  }

  private void pump(Socket c, int id) {
    try {
      BufferedReader r = new BufferedReader(new InputStreamReader(c.getInputStream(), "UTF-8"));
      String l;
      while ((l = r.readLine()) != null) {
        q.add(id + "\t" + l);
        while (q.size() > 900) q.poll();
      }
    } catch (Exception e) { }
  }

  private void attachHost(Socket c, int g) throws IOException {
    c.setTcpNoDelay(true);
    c.setKeepAlive(true);
    final Cl me;
    synchronized (this) {
      if (g != gen) { c.close(); return; }
      int id = 0;
      for (int i = 1; i <= MAXC; i++) if (cl[i] == null) { id = i; break; }
      if (id == 0) {
        try { c.getOutputStream().write("{\"t\":\"full\"}\n".getBytes("UTF-8")); c.getOutputStream().flush(); } catch (Exception e) { }
        c.close();
        return;
      }
      me = new Cl(id, c);
      cl[id] = me;
      status = "conn";
    }
    final int gg = g;
    new Thread(new Runnable() { public void run() {
      pump(me.s, me.id);
      synchronized (PVNet.this) {
        if (gg != gen) return;
        if (cl[me.id] == me) cl[me.id] = null;
        drop(me);
        q.add(me.id + "\t{\"t\":\"bye\"}");
        status = count() > 0 ? "conn" : "wait";
      }
    } }).start();
  }

  private void attachGuest(Socket c, int g) throws IOException {
    c.setTcpNoDelay(true);
    c.setKeepAlive(true);
    synchronized (this) {
      if (g != gen) { c.close(); return; }
      cl[0] = new Cl(0, c);
      status = "conn";
    }
    pump(c, 0);
    if (g == gen) status = "lost";
  }

  private void write(final Cl c, final String s) {
    if (c == null || c.pending.get() > 80) return;
    c.pending.incrementAndGet();
    try {
      c.wr.execute(new Runnable() { public void run() {
        try { c.out.write((s + "\n").getBytes("UTF-8")); c.out.flush(); }
        catch (Exception e) { try { c.s.close(); } catch (Exception e2) { } if (!hostMode) status = "lost"; }
        c.pending.decrementAndGet();
      } });
    } catch (Exception e) { c.pending.decrementAndGet(); }
  }

  /** Hôte : envoie à tous les invités. Invité : envoie à l'hôte. */
  @JavascriptInterface
  public void send(String s) {
    if (hostMode) { for (int i = 1; i <= MAXC; i++) write(cl[i], s); }
    else write(cl[0], s);
  }

  /** Hôte : envoie à un seul invité. */
  @JavascriptInterface
  public void sendTo(int id, String s) {
    if (id < 0 || id > MAXC) return;
    write(cl[id], s);
  }

  /** Messages reçus, une ligne par message, préfixée par l'id de l'expéditeur et une tabulation. */
  @JavascriptInterface
  public String pollN() {
    StringBuilder b = new StringBuilder();
    String l;
    int n = 0;
    while (n < 400 && (l = q.poll()) != null) {
      if (b.length() > 0) b.append('\n');
      b.append(l);
      n++;
    }
    return b.toString();
  }

  /** Ancienne version : messages sans id. */
  @JavascriptInterface
  public String poll() {
    StringBuilder b = new StringBuilder();
    String l;
    int n = 0;
    while (n < 300 && (l = q.poll()) != null) {
      int k = l.indexOf('\t');
      if (b.length() > 0) b.append('\n');
      b.append(k >= 0 ? l.substring(k + 1) : l);
      n++;
    }
    return b.toString();
  }
}
'''
PVNOTIF_JAVA = r'''package __PKG__;

import android.Manifest;
import android.app.Activity;
import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Build;
import android.webkit.JavascriptInterface;
import org.json.JSONArray;
import org.json.JSONObject;

public class PVNotif {
  private final Activity act;
  public PVNotif(Activity a) { act = a; }

  @JavascriptInterface
  public void request() {
    if (Build.VERSION.SDK_INT >= 33) {
      act.runOnUiThread(new Runnable() { public void run() {
        try {
          if (act.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED)
            act.requestPermissions(new String[] { Manifest.permission.POST_NOTIFICATIONS }, 4242);
        } catch (Exception e) { }
      } });
    }
  }

  private PendingIntent pi(int id, String title, String text) {
    Intent i = new Intent(act, PVNotifReceiver.class);
    i.putExtra("id", id);
    i.putExtra("title", title == null ? "" : title);
    i.putExtra("text", text == null ? "" : text);
    int fl = PendingIntent.FLAG_UPDATE_CURRENT;
    if (Build.VERSION.SDK_INT >= 23) fl |= PendingIntent.FLAG_IMMUTABLE;
    return PendingIntent.getBroadcast(act, id, i, fl);
  }

  @JavascriptInterface
  public void schedule(String json) {
    try {
      AlarmManager am = (AlarmManager) act.getSystemService(Context.ALARM_SERVICE);
      JSONArray a = new JSONArray(json);
      for (int k = 0; k < a.length(); k++) {
        JSONObject o = a.getJSONObject(k);
        int id = o.getInt("id");
        long at = o.getLong("at");
        PendingIntent p = pi(id, o.optString("title"), o.optString("text"));
        if (Build.VERSION.SDK_INT >= 23) am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, p);
        else am.set(AlarmManager.RTC_WAKEUP, at, p);
      }
    } catch (Exception e) { }
  }

  @JavascriptInterface
  public void cancel() {
    try {
      AlarmManager am = (AlarmManager) act.getSystemService(Context.ALARM_SERVICE);
      for (int id = 1; id <= 3; id++) am.cancel(pi(id, "", ""));
    } catch (Exception e) { }
  }
}
'''
PVNOTIFR_JAVA = r'''package __PKG__;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

public class PVNotifReceiver extends BroadcastReceiver {
  @Override
  public void onReceive(Context c, Intent i) {
    try {
      NotificationManager nm = (NotificationManager) c.getSystemService(Context.NOTIFICATION_SERVICE);
      String ch = "pv_reminders";
      if (Build.VERSION.SDK_INT >= 26) {
        nm.createNotificationChannel(new NotificationChannel(ch, "Rappels Phantom Velocity", NotificationManager.IMPORTANCE_DEFAULT));
      }
      Intent launch = c.getPackageManager().getLaunchIntentForPackage(c.getPackageName());
      Notification.Builder b = Build.VERSION.SDK_INT >= 26 ? new Notification.Builder(c, ch) : new Notification.Builder(c);
      b.setContentTitle(i.getStringExtra("title")).setContentText(i.getStringExtra("text"));
      b.setSmallIcon(c.getApplicationInfo().icon).setAutoCancel(true);
      if (launch != null) {
        int fl = PendingIntent.FLAG_UPDATE_CURRENT;
        if (Build.VERSION.SDK_INT >= 23) fl |= PendingIntent.FLAG_IMMUTABLE;
        b.setContentIntent(PendingIntent.getActivity(c, 0, launch, fl));
      }
      nm.notify(i.getIntExtra("id", 1), b.build());
    } catch (Exception e) { }
  }
}
'''
for f in glob.glob('android/app/src/main/java/**/MainActivity.java', recursive=True):
    pkg = open(f).read().split('package ')[1].split(';')[0]
    open(os.path.join(os.path.dirname(f), 'PVNet.java'), 'w').write(PVNET_JAVA.replace('__PKG__', pkg))
    open(os.path.join(os.path.dirname(f), 'PVNotif.java'), 'w').write(PVNOTIF_JAVA.replace('__PKG__', pkg))
    open(os.path.join(os.path.dirname(f), 'PVNotifReceiver.java'), 'w').write(PVNOTIFR_JAVA.replace('__PKG__', pkg))
    open(f, 'w').write(
        f'package {pkg};\nimport android.os.Bundle;\nimport android.view.WindowManager;\nimport com.getcapacitor.BridgeActivity;\n'
        'public class MainActivity extends BridgeActivity {\n'
        '  @Override public void onCreate(Bundle b) {\n'
        '    super.onCreate(b);\n'
        '    getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);\n'
        '    try { getBridge().getWebView().addJavascriptInterface(new PVNet(), "PVNet"); } catch (Exception e) { }\n'
        '    try { getBridge().getWebView().addJavascriptInterface(new PVNotif(this), "PVNotif"); } catch (Exception e) { }\n'
        '  }\n}\n')

# --- paysage automatique (capteur) : plus besoin de tourner à la main
mf = 'android/app/src/main/AndroidManifest.xml'
m = open(mf).read()
m = m.replace('android:launchMode="singleTask"', 'android:launchMode="singleTask" android:screenOrientation="sensorLandscape"', 1)
if 'POST_NOTIFICATIONS' not in m:
    m = m.replace('<application', '<uses-permission android:name="android.permission.POST_NOTIFICATIONS" />\n    <application', 1)
if 'PVNotifReceiver' not in m:
    m = m.replace('</application>', '    <receiver android:name=".PVNotifReceiver" android:exported="false" />\n    </application>', 1)
open(mf, 'w').write(m)

# --- fond sombre
cfg = json.load(open('capacitor.config.json'))
cfg['backgroundColor'] = '#05040a'
json.dump(cfg, open('capacitor.config.json', 'w'), indent=2)
print('Personnalisation terminée')
