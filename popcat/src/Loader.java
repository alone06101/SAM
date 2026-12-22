import java.lang.reflect.Constructor;
import java.lang.reflect.Proxy;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Base64;

/**
 * 以 app_process 方式加载 PopCat 自带 libbox.so，用 LocalProxyService 起一个
 * 不带 VPN 的本地 mixed 代理（配置见 ../config.json，默认 127.0.0.1:23334）。
 * 依赖：同目录 libbox.so、classes5.dex（从 PopCat APK 里抽）、config.json
 */
public class Loader {
    public static void main(String[] args) throws Exception {
        String libPath = args[0];
        String cfgPath = args[1];
        String hydraB64 = args[2];

        System.load(libPath);

        Class<?> libbox = Class.forName("io.nekohasekai.libbox.Libbox");
        byte[] key = Base64.getDecoder().decode(hydraB64.trim());
        libbox.getMethod("setProviderKey", byte[].class).invoke(null, (Object) key);
        System.out.println("[*] provider key set, len=" + key.length);

        Class<?> hlh = Class.forName("io.nekohasekai.libbox.HeadlessLogHandler");
        Object handler = Proxy.newProxyInstance(Loader.class.getClassLoader(), new Class<?>[]{hlh},
            (p, m, a) -> {
                if ("onLog".equals(m.getName()) && a != null && a.length == 2)
                    System.out.println("[log][" + a[0] + "] " + a[1]);
                return null;
            });

        String config = new String(Files.readAllBytes(Paths.get(cfgPath)), "UTF-8");
        Class<?> lps = Class.forName("io.nekohasekai.libbox.LocalProxyService");
        Constructor<?> ctor = lps.getDeclaredConstructor(String.class, hlh);
        Object svc = ctor.newInstance(config, handler);
        System.out.println("[*] LocalProxyService started");
        Runtime.getRuntime().addShutdownHook(new Thread(() -> {
            try { svc.getClass().getMethod("close").invoke(svc); } catch (Throwable ignored) {}
        }));
        Thread.sleep(Long.MAX_VALUE);
    }
}
