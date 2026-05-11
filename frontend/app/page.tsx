"use client";

import { useState, useRef } from 'react';
import { Button } from '@/components/ui/button';
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select';
import { Card } from '@/components/ui/card';
import { Textarea } from '@/components/ui/textarea';
import { Badge } from '@/components/ui/badge';
import { Play, Copy, Trash2, Terminal, Code, Keyboard } from 'lucide-react';
import { cn } from '@/lib/utils';

const LANGUAGES = [
  { value: 'python', label: 'Python', extension: '.py' },
  { value: 'java', label: 'Java', extension: '.java' },
  { value: 'cpp', label: 'C++', extension: '.cpp' },
];

const SAMPLE_CODE = {
  python: `# Python Example
name = input("Enter your name: ")
n = int(input("Enter a number: "))

print(f"Hello, {name}!")
print(f"Fibonacci sequence up to F({n}):")

def fibonacci(x):
    if x <= 1:
        return x
    return fibonacci(x - 1) + fibonacci(x - 2)

for i in range(n):
    print(f"  F({i}) = {fibonacci(i)}")`,
  java: `// Java Example
import java.util.Scanner;

public class Main {
    public static void main(String[] args) {
        Scanner sc = new Scanner(System.in);
        System.out.print("Enter your name: ");
        String name = sc.nextLine();
        System.out.print("Enter a number: ");
        int n = sc.nextInt();

        System.out.println("Hello, " + name + "!");
        System.out.println("Fibonacci sequence up to F(" + n + "):");
        for (int i = 0; i < n; i++) {
            System.out.println("  F(" + i + ") = " + fibonacci(i));
        }
    }

    static int fibonacci(int x) {
        if (x <= 1) return x;
        return fibonacci(x - 1) + fibonacci(x - 2);
    }
}`,
  cpp: `// C++ Example
#include <iostream>
#include <string>
using namespace std;

int fibonacci(int x) {
    if (x <= 1) return x;
    return fibonacci(x - 1) + fibonacci(x - 2);
}

int main() {
    string name;
    int n;

    cout << "Enter your name: ";
    getline(cin, name);
    cout << "Enter a number: ";
    cin >> n;

    cout << "Hello, " << name << "!" << endl;
    cout << "Fibonacci sequence up to F(" << n << "):" << endl;
    for (int i = 0; i < n; i++) {
        cout << "  F(" << i << ") = " << fibonacci(i) << endl;
    }
    return 0;
}`,
};

const SAMPLE_INPUT = {
  python: `Alice\n8`,
  java: `Alice\n8`,
  cpp: `Alice\n8`,
};

const API_BASE = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

function formatCompletedOutput(data: {
  output?: { stdout?: string; stderr?: string; returncode?: number };
}) {
  const stdout = data.output?.stdout ?? "";
  const stderr = data.output?.stderr ?? "";
  const exitCode = data.output?.returncode ?? "N/A";
  let text = "";
  if (stdout) text += stdout;
  if (stderr) text += (text ? "\n" : "") + `stderr:\n${stderr}`;
  text += (text ? "\n" : "") + `Exit Code: ${exitCode}`;
  return text;
}

export default function Home() {
  const [selectedLanguage, setSelectedLanguage] = useState('python');
  const [code, setCode] = useState(SAMPLE_CODE.python);
  const [userInput, setUserInput] = useState(SAMPLE_INPUT.python);
  const [output, setOutput] = useState('');
  const [isRunning, setIsRunning] = useState(false);
  const eventSourceRef = useRef<EventSource | null>(null);
  const streamFinishedRef = useRef(false);

  const handleLanguageChange = (language: string) => {
    setSelectedLanguage(language);
    setCode(SAMPLE_CODE[language as keyof typeof SAMPLE_CODE] || '');
    setUserInput(SAMPLE_INPUT[language as keyof typeof SAMPLE_INPUT] || '');
    setOutput('');
  };

  const closeResultStream = () => {
    if (eventSourceRef.current) {
      eventSourceRef.current.close();
      eventSourceRef.current = null;
    }
  };

  const handleRunCode = async () => {
    closeResultStream();
    streamFinishedRef.current = false;
    setIsRunning(true);
    setOutput("Submitting code to processing queue...");

    try {
      const response = await fetch(`${API_BASE}/submit-code`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          code,
          language: selectedLanguage,
          input_data: userInput,
          user_id: "frontend-user",
        }),
      });

      if (!response.ok) {
        const err = await response.json().catch(() => null);
        throw new Error(err?.detail || `HTTP error ${response.status}`);
      }

      const result = await response.json();

      setOutput(
        `Request ID: ${result.request_id}\n` +
        `Status: ${result.status}\n\n` +
        `Waiting for execution result (SSE)...`
      );

      const es = new EventSource(`${API_BASE}/stream-result/${result.request_id}`);
      eventSourceRef.current = es;

      es.onmessage = (ev) => {
        try {
          const data = JSON.parse(ev.data);
          if (data.error) {
            streamFinishedRef.current = true;
            closeResultStream();
            setOutput(
              (prev) =>
                prev +
                `\n\n${data.detail ?? data.error}`
            );
            setIsRunning(false);
            return;
          }
          if (data.status === "completed") {
            streamFinishedRef.current = true;
            closeResultStream();
            setOutput(formatCompletedOutput(data));
            setIsRunning(false);
          }
        } catch {
          streamFinishedRef.current = true;
          closeResultStream();
          setOutput("Invalid response from result stream.");
          setIsRunning(false);
        }
      };

      es.onerror = () => {
        if (streamFinishedRef.current) {
          return;
        }
        closeResultStream();
        void (async () => {
          try {
            const res = await fetch(`${API_BASE}/get-result/${result.request_id}`);
            const data = await res.json();
            if (data.status === "completed") {
              setOutput(formatCompletedOutput(data));
            } else {
              setOutput((prev) => prev + "\n\nSSE connection closed. Try again or refresh.");
            }
          } catch {
            setOutput((prev) => prev + "\n\nLost connection while waiting for results.");
          }
          setIsRunning(false);
        })();
      };
    } catch (error: unknown) {
      const message = error instanceof Error ? error.message : String(error);
      setOutput(`Connection Error: ${message}`);
      setIsRunning(false);
    }
  };

  const handleCopyCode = () => {
    navigator.clipboard.writeText(code);
  };

  const handleClearEditor = () => {
    closeResultStream();
    setCode('');
    setUserInput('');
    setOutput('');
    setIsRunning(false);
  };

  const handleClearOutput = () => {
    closeResultStream();
    setOutput('');
    setIsRunning(false);
  };

  const selectedLang = LANGUAGES.find(lang => lang.value === selectedLanguage);

  return (
    <div className="min-h-screen bg-slate-900 text-white">
      {/* Header */}
      <div className="border-b border-slate-800 bg-slate-800/50">
        <div className="max-w-7xl mx-auto px-4 py-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <Code className="h-6 w-6 text-blue-400" />
              <h1 className="text-xl font-semibold">Code Runner</h1>
            </div>
            <Badge variant="secondary" className="bg-slate-700 text-slate-300">
              {selectedLang?.label} {selectedLang?.extension}
            </Badge>
          </div>
        </div>
      </div>

      <div className="max-w-7xl mx-auto p-4 gap-4 grid grid-cols-1 lg:grid-cols-2 min-h-[calc(100vh-80px)]">
        {/* Code Editor Section */}
        <Card className="bg-slate-800 border-slate-700 flex flex-col">
          <div className="flex items-center justify-between p-4 border-b border-slate-700">
            <div className="flex items-center gap-3">
              <Code className="h-4 w-4 text-slate-400" />
              <span className="text-sm font-medium text-slate-300">Editor</span>
            </div>
            <div className="flex items-center gap-2">
              <Select value={selectedLanguage} onValueChange={handleLanguageChange}>
                <SelectTrigger className="w-32 bg-slate-700 border-slate-600 text-slate-200">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent className="bg-slate-700 border-slate-600">
                  {LANGUAGES.map((lang) => (
                    <SelectItem key={lang.value} value={lang.value} className="text-slate-200 focus:bg-slate-600">
                      {lang.label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
              <Button
                variant="outline"
                size="sm"
                onClick={handleCopyCode}
                className="border-slate-600 text-slate-300 hover:bg-slate-700"
              >
                <Copy className="h-3 w-3" />
              </Button>
              <Button
                variant="outline"
                size="sm"
                onClick={handleClearEditor}
                className="border-slate-600 text-slate-300 hover:bg-slate-700"
              >
                <Trash2 className="h-3 w-3" />
              </Button>
            </div>
          </div>
          <div className="flex-1 p-0">
            <Textarea
              value={code}
              onChange={(e) => setCode(e.target.value)}
              placeholder="Write your code here..."
              className="w-full h-full min-h-[350px] resize-none border-0 bg-slate-900 text-slate-100 font-mono text-sm leading-relaxed focus-visible:ring-0 focus-visible:ring-offset-0"
            />
          </div>
          <div className="px-4 pt-3 pb-2 border-t border-slate-700">
            <div className="flex items-center gap-2 mb-2">
              <Keyboard className="h-3 w-3 text-slate-400" />
              <span className="text-xs font-medium text-slate-400 uppercase tracking-wider">Input (stdin)</span>
            </div>
            <Textarea
              value={userInput}
              onChange={(e) => setUserInput(e.target.value)}
              placeholder="Enter input for your program (one value per line)..."
              className="w-full h-20 resize-none border border-slate-700 bg-slate-900 text-slate-100 font-mono text-sm leading-relaxed focus-visible:ring-0 focus-visible:ring-offset-0 rounded-md"
            />
          </div>
          <div className="p-4 pt-2">
            <Button
              onClick={handleRunCode}
              disabled={isRunning || !code.trim()}
              className="w-full bg-green-600 hover:bg-green-700 disabled:bg-slate-700"
            >
              <Play className={cn("h-4 w-4 mr-2", isRunning && "animate-spin")} />
              {isRunning ? 'Running...' : 'Run Code'}
            </Button>
          </div>
        </Card>

        {/* Output Console Section */}
        <Card className="bg-slate-800 border-slate-700 flex flex-col">
          <div className="flex items-center justify-between p-4 border-b border-slate-700">
            <div className="flex items-center gap-3">
              <Terminal className="h-4 w-4 text-slate-400" />
              <span className="text-sm font-medium text-slate-300">Output Console</span>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={handleClearOutput}
              className="border-slate-600 text-slate-300 hover:bg-slate-700"
            >
              <Trash2 className="h-3 w-3" />
            </Button>
          </div>
          <div className="flex-1 p-4">
            <div className="bg-slate-900 rounded-md p-4 h-full min-h-[400px] overflow-auto">
              <pre className="text-sm text-slate-300 font-mono whitespace-pre-wrap">
                {output || 'Click "Run Code" to see the output...'}
              </pre>
            </div>
          </div>
        </Card>
      </div>
    </div>
  );
}
