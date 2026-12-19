package info.casa.dash;

import android.app.Activity;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.view.View;
import android.webkit.*;
import java.io.ByteArrayOutputStream;
import java.net.*;

/** So o dash da casa, em tela cheia. O tablet nao resolve .local, entao usa o IP e, se ele mudar, pergunta por mDNS. */
public class Dash extends Activity {
  static final String NOME = "homelauncher.local", IP = "@DASH_IP@";   // o monta.sh troca pelo DASH_IP do .env
  final Handler h = new Handler(Looper.getMainLooper());
  WebView w;
  boolean falhou;

  String ip() { return getPreferences(0).getString("ip", IP); }
  void abre() { falhou = false; w.loadUrl("http://" + ip() + "/casa/"); }

  @Override protected void onCreate(Bundle b) {
    super.onCreate(b);
    w = new WebView(this);
    w.setBackgroundColor(0xff141312);
    WebSettings s = w.getSettings();
    s.setJavaScriptEnabled(true);
    s.setDomStorageEnabled(true);
    s.setAllowFileAccess(false);
    s.setTextZoom(100);
    w.setWebViewClient(new WebViewClient() {
      @Override public boolean shouldOverrideUrlLoading(WebView v, WebResourceRequest r) { return !ip().equals(r.getUrl().getHost()); }
      @Override public void onReceivedError(WebView v, WebResourceRequest r, WebResourceError e) { if (r.isForMainFrame()) deNovo(); }
      @Override public void onReceivedHttpError(WebView v, WebResourceRequest r, WebResourceResponse e) { if (r.isForMainFrame()) deNovo(); }
      @Override public boolean onRenderProcessGone(WebView v, RenderProcessGoneDetail d) { recreate(); return true; }
    });
    setContentView(w);
    abre();
  }

  void deNovo() {
    if (falhou) return;
    falhou = true;
    w.loadDataWithBaseURL(null, "<body style='background:#141312;color:#8f897f;font:20px sans-serif;display:grid;place-items:center;height:90vh'>Procurando o servidor da casa…", "text/html", "utf-8", null);
    new Thread(() -> {
      String novo = procura();
      if (novo != null) getPreferences(0).edit().putString("ip", novo).apply();
      h.postDelayed(() -> { if (!isDestroyed()) abre(); }, 4000);
    }).start();
  }

  /** Pergunta mDNS comum; precisa de alguem na rede respondendo por homelauncher.local. */
  static String procura() {
    try (DatagramSocket s = new DatagramSocket()) {
      s.setSoTimeout(1500);
      ByteArrayOutputStream o = new ByteArrayOutputStream();
      o.write(new byte[] {0, 7, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0});
      for (String p : NOME.split("\\.")) { o.write(p.length()); o.write(p.getBytes("US-ASCII")); }
      o.write(new byte[] {0, 0, 1, 0, 1});
      byte[] q = o.toByteArray(), r = new byte[512];
      for (int i = 0; i < 4; i++) {
        s.send(new DatagramPacket(q, q.length, InetAddress.getByName("224.0.0.251"), 5353));
        try {
          DatagramPacket p = new DatagramPacket(r, r.length);
          s.receive(p);
          int n = p.getLength();   // o registro A e o ultimo: os 4 bytes finais sao o IP
          if (n > q.length + 4 && r[1] == 7 && r[7] == 1 && (r[n - 4] & 255) == 192 && (r[n - 3] & 255) == 168)
            return "192.168." + (r[n - 2] & 255) + "." + (r[n - 1] & 255);
        } catch (SocketTimeoutException e) { }
      }
    } catch (Exception e) { }
    return null;
  }

  @Override public void onWindowFocusChanged(boolean f) {
    super.onWindowFocusChanged(f);
    if (f) getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY | View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION
      | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION);
  }
  @Override public void onBackPressed() { }   // tela de parede: voltar nao fecha; sai pelo gesto de inicio
}
