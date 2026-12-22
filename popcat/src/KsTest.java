import java.security.KeyStore;
import java.util.Base64;
import javax.crypto.Cipher;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/**
 * 用 App 自己的 uid 打开 AndroidKeyStore，解 popcat_secrets.xml 里 AES-GCM 封装的密文。
 * 输出最后一行固定为  PLAINTEXT=<base64>
 * 用法：setuidgid <uid>:<uid> app_process -Djava.class.path=kstest.dex / KsTest "<密文base64>"
 */
public class KsTest {
    public static void main(String[] args) throws Exception {
        String b64 = args[0];
        byte[] raw = Base64.getDecoder().decode(b64);
        byte[] iv = new byte[12];
        System.arraycopy(raw, 0, iv, 0, 12);
        byte[] ct = new byte[raw.length - 12];
        System.arraycopy(raw, 12, ct, 0, ct.length);

        System.out.println("uid=" + android.os.Process.myUid());
        // app_process 默认不注册 JCA 的 AndroidKeyStore provider
        Class.forName("android.security.keystore2.AndroidKeyStoreProvider")
             .getDeclaredMethod("install").invoke(null);

        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        SecretKey key = (SecretKey) ks.getKey("com.popcat.secret.kek", null);
        Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
        c.init(Cipher.DECRYPT_MODE, key, new GCMParameterSpec(128, iv));
        System.out.println("PLAINTEXT=" + new String(c.doFinal(ct), "UTF-8"));
    }
}
