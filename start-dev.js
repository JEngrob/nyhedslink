#!/usr/bin/env node
/**
 * Development server starter
 * Ensures correct Python is used by prepending to PATH
 */
const { exec, spawn } = require('child_process');
const path = require('path');
const fs = require('fs');

const pythonPath = 'C:\\Users\\dq17877\\AppData\\Local\\Programs\\Python\\Python312\\python.exe';
const pythonDir = 'C:\\Users\\dq17877\\AppData\\Local\\Programs\\Python\\Python312';
const projectRoot = __dirname;
const frontendUrl = 'http://localhost:3002';

// Prepend Python directory to PATH to ensure correct version is used
const env = {
  ...process.env,
  PATH: `${pythonDir};${pythonDir}\\Scripts;${process.env.PATH}`,
  PYTHONUNBUFFERED: '1'
};

console.log('\n🚀 Starting Randers News Scraper\n');
console.log('📱 Frontend:  ' + frontendUrl);
console.log('🔧 Backend:   http://localhost:8002');
console.log('📚 API Docs:  http://localhost:8002/docs\n');
console.log('Press Ctrl+C to stop all servers\n');

// Start backend (without --reload during active scraping to prevent interruptions)
// Use --reload for development, remove it during long-running scraping tasks
const backendCmd = `"${pythonPath}" -m uvicorn backend.main:app --host 0.0.0.0 --port 8002`;
const backend = exec(backendCmd, {
  cwd: projectRoot,
  shell: true,
  env: env
});

backend.stdout.on('data', (data) => {
  console.log(`[backend] ${data}`);
});

backend.stderr.on('data', (data) => {
  console.log(`[backend] ${data}`);
});

// Start frontend after a short delay
setTimeout(() => {
  const frontendCmd = 'npm run dev';
  const frontend = exec(frontendCmd, {
    cwd: path.join(projectRoot, 'frontend'),
    shell: true
  });

  frontend.stdout.on('data', (data) => {
    console.log(`[frontend] ${data}`);
  });

  frontend.stderr.on('data', (data) => {
    console.log(`[frontend] ${data}`);
  });

  // Open Chrome after frontend is ready
  setTimeout(() => {
    console.log('🌐 Opening Chrome...\n');
    const chromePathWin = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe';
    const chromePathWin2 = 'C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe';
    
    let chromePath = null;
    
    if (fs.existsSync(chromePathWin)) {
      chromePath = chromePathWin;
    } else if (fs.existsSync(chromePathWin2)) {
      chromePath = chromePathWin2;
    }
    
    if (chromePath) {
      spawn(chromePath, [frontendUrl], { detached: true });
    } else {
      console.log('⚠️  Chrome not found, open manually: ' + frontendUrl);
    }
  }, 3000);

  // Handle cleanup
  process.on('SIGINT', () => {
    console.log('\n\n🛑 Stopping servers...');
    backend.kill();
    frontend.kill();
    setTimeout(() => {
      process.exit(0);
    }, 1000);
  });
}, 1000);
