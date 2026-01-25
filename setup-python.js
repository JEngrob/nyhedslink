#!/usr/bin/env node
/**
 * Setup script to install Python dependencies
 */
const { execSync } = require('child_process');
const path = require('path');

const pythonPath = 'C:\\Users\\dq17877\\AppData\\Local\\Programs\\Python\\Python312\\python.exe';
const projectRoot = __dirname;

console.log('📦 Installing Python dependencies...');

try {
  execSync(`"${pythonPath}" -m pip install -r backend\\requirements.txt`, {
    cwd: projectRoot,
    stdio: 'inherit',
    shell: true
  });
  console.log('✅ Python dependencies installed successfully!\n');
} catch (error) {
  console.error('❌ Failed to install Python dependencies');
  process.exit(1);
}
