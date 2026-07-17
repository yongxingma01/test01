import java.io.*;
import java.util.*;

public class Main {

    public static void main(String[] args) {
        // 假设总缓存大小为  50 100 200
        int cacheSize = 100;

        S3FIFO cache = new S3FIFO(cacheSize);


        // 从CSV文件读取数据（假设文件名为"1110.csv"）
        List<String> requests = readRequestsFromFile("src//trace.txt");
                            //1110.csv trace.txt twitter_cluster52.csv

        // 运行并显示结果
        cache.runAndPrintStats(requests);
    }

    // 从CSV文件读取请求数据
    public static List<String> readRequestsFromFile(String fileName) {
        List<String> requests = new ArrayList<>();
        try (BufferedReader br = new BufferedReader(new FileReader(fileName))) {
            String line;
            while ((line = br.readLine()) != null) {
                String[] parts = line.split(",");
                requests.addAll(Arrays.asList(parts));
            }
        } catch (IOException e) {
            e.printStackTrace();
        }
        return requests;
    }
}
