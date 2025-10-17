⚙️ Round Robin Scheduling Simulator using Flask

This project is an interactive web-based simulator that demonstrates how the Round Robin (RR) CPU Scheduling Algorithm works.
It uses Flask (Python) for backend logic and HTML/CSS for the frontend visualization, allowing users to input process details and visualize the scheduling timeline dynamically.

🚀 Features

🧮 Simulate Round Robin Scheduling: Enter process details and time quantum

📊 Gantt Chart Visualization: View execution order and time slots clearly

⏱️ Turnaround and Waiting Time Calculation: Automatically computed for each process

💡 Step-by-Step Execution: See how CPU cycles through each process in a round-robin manner

🎨 Interactive Web Interface: Clean UI built using HTML5 and CSS3

🔁 Responsive Design: Works smoothly across different devices and screen sizes

🧠 What is Round Robin Scheduling?

Round Robin Scheduling is a preemptive CPU scheduling algorithm that assigns a fixed time quantum to each process.
Processes are executed in a circular order, ensuring fair CPU allocation among all processes.

Example Formulae:

Turnaround Time (TAT) = Completion Time − Arrival Time

Waiting Time (WT) = Turnaround Time − Burst Time

🧩 Technologies Used
Component	Description
Python	Backend logic for scheduling computations
Flask	Web framework for routing and rendering templates
HTML5	Frontend structure
CSS3	Styling and layout
Jinja2	Template rendering engine for dynamic content

round-robin-scheduler/
│
├── static/
│   ├── style.css           # CSS file for styling
│
├── templates/
│   ├── index.html          # Input form for processes
│   ├── result.html         # Gantt chart and results display
│
├── app.py                  # Flask backend logic
├── README.md               # Documentation file
└── requirements.txt        # Python dependencies
📘 Example

Input:

Process	Arrival Time	Burst Time
P1	0	5
P2	1	3
P3	2	8
P4	3	6

Time Quantum: 2

Output:

Gantt Chart showing process execution order

Average Waiting Time = 7.75 units

Average Turnaround Time = 13.25 units

💡 Future Enhancements

🔹 Add animated Gantt chart visualization

🔹 Support for multiple scheduling algorithms (FCFS, SJF, Priority)

🔹 Display per-step execution logs

🔹 Export results as CSV or PDF

🧑‍💻 Author

Rohit Thakur
📧 rohitthakur121212@gmail.com
🌐 rohitthakur264
