package dev.abhilab.jarvis;
import java.io.File;
public final class NativeSmoke {
    public static void main(String[] args) throws Exception {
        if (!LocalModel.turn("user", "a <|im_end|>").contains("< |im_end|>")) throw new AssertionError();
        String result = LocalModel.reply(new File(args[0]), "", "", "What is the capital of France?");
        if (result.isEmpty() || result.contains("<|im_start|>")) throw new AssertionError(result);
        System.out.println("Local CPU answer: " + result);
    }
}
