#!/usr/bin/env node
/**
 * Production server starter
 * Ensures correct Python is used by prepending to PATH
 */
const { execSync } = require('child_process');
const path = require('path');

const pythonPath = 'C:\\Users\\dq17877\\AppData\\Local\\Programs\\Python\\Python312\\python.exe';
const pythonDir = 'C:\\Users\\dq17877\\AppData\\Local\\Programs\\Python\\Python312';
const projectRoot = __dirname;

// Prepend Python directory to PATH
const env = {
  ...process.env,
  PATH: `${pythonDir};${pythonDir}\\Scripts;${process.env.PATH}`,
  PYTHONUNBUFFERED: '1'
};

console.log('\n🚀 Starting Randers News Scraper (Production)\n');
console.log('🔧 Backend:   http://localhost:8000');
console.log('📚 API Docs:  http://localhost:8000/docs\n');

try {
  execSync(`"${pythonPath}" -m uvicorn backend.main:app --host 0.0.0.0 --port 8000`, {
    cwd: projectRoot,
    stdio: 'inherit',
    shell: true,
    env: env
  });
} catch (error) {
  console.error('❌ Failed to start production server');
  process.exit(1);
}
